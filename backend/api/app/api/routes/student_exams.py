"""API danh cho sinh vien (app di dong): danh sach de, lam bai, nop bai, xem ket qua.

Bao mat: moi luot thi chi chu so huu xem duoc (404 voi nguoi khac); trong luc thi server
KHONG gui dap an dung / co dung / goi y; ket qua chi tra ve sau khi da cham."""

import json
import random
import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.exam_models import (
    Attempt,
    AttemptAnswer,
    AttemptStatus,
    Exam,
    ExamStatus,
    Question,
    QuestionOption,
)
from app.exam_schemas import (
    AnswerIn,
    AnswerSaved,
    AttemptResult,
    AttemptSession,
    AttemptSummary,
    ReviewGroup,
    ReviewOption,
    ReviewQuestion,
    StudentExamItem,
    StudentExamsOut,
)
from app.exam_service import (
    as_utc,
    attempt_layout,
    finalize_if_expired,
    grade_attempt,
    is_expired,
    make_layout,
    open_session_for,
    render_layout,
    utcnow,
)

router = APIRouter(tags=["exams"])


def _remaining(attempt: Attempt) -> int:
    return max(0, int((as_utc(attempt.deadline_at) - utcnow()).total_seconds()))


def _get_own_attempt(session: SessionDep, user: CurrentUser, attempt_id: uuid.UUID) -> tuple[Attempt, Exam]:
    attempt = session.get(Attempt, attempt_id)
    # Khong tiet lo su ton tai bai cua nguoi khac: tra 404 (giang vien xem qua API /admin)
    if not attempt or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài làm")
    exam = session.get(Exam, attempt.exam_id)
    assert exam is not None
    return finalize_if_expired(session, attempt, exam), exam


def _summary(attempt: Attempt, exam: Exam) -> AttemptSummary:
    graded = attempt.status == AttemptStatus.submitted
    return AttemptSummary(
        attempt_id=attempt.id,
        exam_id=exam.id,
        exam_title=exam.title,
        status=attempt.status,
        started_at=attempt.started_at,
        deadline_at=attempt.deadline_at,
        submitted_at=attempt.submitted_at,
        auto_submitted=attempt.auto_submitted,
        total_questions=attempt.total_questions or exam.total_questions,
        correct_count=attempt.correct_count if graded else 0,
        wrong_count=attempt.wrong_count if graded else 0,
        skipped_count=attempt.skipped_count if graded else 0,
        score=attempt.score if graded else 0,
    )


def _answers(session: SessionDep, attempt: Attempt) -> list[AttemptAnswer]:
    return list(session.exec(select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)).all())


def _session_out(session: SessionDep, attempt: Attempt, exam: Exam) -> AttemptSession:
    answers = _answers(session, attempt)
    return AttemptSession(
        attempt_id=attempt.id,
        exam_id=exam.id,
        exam_title=exam.title,
        status=attempt.status,
        duration_minutes=exam.duration_minutes,
        total_questions=exam.total_questions,
        started_at=attempt.started_at,
        deadline_at=attempt.deadline_at,
        server_time=utcnow(),
        remaining_seconds=_remaining(attempt),
        parts=render_layout(attempt_layout(attempt, exam), exam),
        answers={str(a.question_id): str(a.selected_option_id) for a in answers if a.selected_option_id},
        answer_seq={str(a.question_id): a.client_seq for a in answers},
    )


# ------------------------------------------------------------------ danh sach de


@router.get("/exams", response_model=StudentExamsOut)
def list_open_exams(session: SessionDep, current_user: CurrentUser) -> Any:
    """De da xuat ban VA co ca thi dang mo (hoac sinh vien con bai dang lam)."""
    exams = session.exec(
        select(Exam).where(Exam.status == ExamStatus.published).order_by(col(Exam.published_at).desc())
    ).all()
    mine = session.exec(select(Attempt).where(Attempt.user_id == current_user.id)).all()
    items = []
    for e in exams:
        my = [a for a in mine if a.exam_id == e.id]
        for a in my:
            finalize_if_expired(session, a, e)
        done = [a.score for a in my if a.status == AttemptStatus.submitted]
        running = [a for a in my if a.status == AttemptStatus.in_progress]
        s = open_session_for(session, e)
        if s is None and not running:
            continue
        used = sum(1 for a in my if s is not None and a.session_id == s.id)
        items.append(
            StudentExamItem(
                id=e.id,
                title=e.title,
                description=e.description,
                duration_minutes=e.duration_minutes,
                total_questions=e.total_questions,
                part_count=len(e.parts),
                session_id=s.id if s else None,
                session_name=s.name if s else None,
                session_end_at=s.end_at if s else None,
                attempts_left=max(0, s.max_attempts - used) if s else 0,
                my_attempt_count=len(done),
                best_score=max(done) if done else None,
                in_progress_attempt_id=running[0].id if running else None,
            )
        )
    return StudentExamsOut(data=items, count=len(items), server_time=utcnow())


# ------------------------------------------------------------------ lam bai


@router.post("/exams/{exam_id}/attempts", response_model=AttemptSession)
def start_attempt(session: SessionDep, current_user: CurrentUser, exam_id: uuid.UUID) -> Any:
    """Tiep tuc luot dang lam (neu con gio), hoac bat dau luot moi trong ca thi dang mo.
    Server quan ly thoi diem bat dau va han nop (UTC)."""
    exam = session.get(Exam, exam_id)
    if not exam or exam.status != ExamStatus.published:
        raise HTTPException(status_code=404, detail="Đề thi không tồn tại hoặc chưa được xuất bản")
    running = session.exec(
        select(Attempt)
        .where(Attempt.exam_id == exam_id)
        .where(Attempt.user_id == current_user.id)
        .where(Attempt.status == AttemptStatus.in_progress)
    ).all()
    for a in running:
        a = finalize_if_expired(session, a, exam)
        if a.status == AttemptStatus.in_progress:
            return _session_out(session, a, exam)
    s = open_session_for(session, exam)
    if s is None:
        raise HTTPException(status_code=403, detail="Chưa có ca thi đang mở cho đề này")
    used = session.exec(
        select(Attempt.id).where(Attempt.session_id == s.id).where(Attempt.user_id == current_user.id)
    ).all()
    if len(used) >= s.max_attempts:
        raise HTTPException(status_code=409, detail=f"Bạn đã dùng hết {s.max_attempts} lượt thi của ca này")
    now = utcnow()
    seed = random.randint(1, 2**31 - 1)
    attempt = Attempt(
        exam_id=exam.id,
        session_id=s.id,
        user_id=current_user.id,
        shuffle_seed=seed,
        layout_json=json.dumps(make_layout(exam, seed)),
        started_at=now,
        deadline_at=now + timedelta(minutes=exam.duration_minutes),
        total_questions=exam.total_questions,
    )
    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    return _session_out(session, attempt, exam)


@router.get("/attempts/{attempt_id}", response_model=AttemptSession)
def get_attempt(session: SessionDep, current_user: CurrentUser, attempt_id: uuid.UUID) -> Any:
    """Mo lai bai (khi app vao nen / khoi dong lai): cung thu tu, dap an da luu, thoi gian con lai."""
    attempt, exam = _get_own_attempt(session, current_user, attempt_id)
    return _session_out(session, attempt, exam)


@router.put("/attempts/{attempt_id}/answers", response_model=AnswerSaved)
def save_answer(session: SessionDep, current_user: CurrentUser, attempt_id: uuid.UUID, body: AnswerIn) -> Any:
    """Luu tam (hoac bo chon, option_id = null) dap an mot cau.
    - Sau han nop (+5 giay do tre mang) hoac da nop: 409, khong nhan sua muon.
    - client_seq <= ban dang luu: bo qua (stale=true) de du lieu cu khong ghi de thay doi moi."""
    attempt, exam = _get_own_attempt(session, current_user, attempt_id)
    if attempt.status != AttemptStatus.in_progress or is_expired(attempt):
        raise HTTPException(status_code=409, detail="Bài làm đã nộp hoặc đã hết giờ, không thể thay đổi đáp án")
    q = session.get(Question, body.question_id)
    if not q or q.exam_id != exam.id:
        raise HTTPException(status_code=422, detail="Câu hỏi không thuộc đề thi này")
    if body.option_id is not None:
        opt = session.get(QuestionOption, body.option_id)
        if not opt or opt.question_id != q.id:
            raise HTTPException(status_code=422, detail="Đáp án không thuộc câu hỏi này")
    ans = session.exec(
        select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id).where(AttemptAnswer.question_id == q.id)
    ).first()
    stale = False
    if ans is None:
        ans = AttemptAnswer(attempt_id=attempt.id, question_id=q.id, client_seq=0)
    elif body.client_seq is not None and body.client_seq <= ans.client_seq:
        # gui lai dung thay doi da luu (retry) -> khong doi; thay doi cu hon -> bo qua
        stale = body.client_seq < ans.client_seq or ans.selected_option_id != body.option_id
        if not stale:
            body = AnswerIn(question_id=q.id, option_id=ans.selected_option_id, client_seq=ans.client_seq)
    if not stale:
        ans.selected_option_id = body.option_id
        ans.client_seq = body.client_seq if body.client_seq is not None else ans.client_seq + 1
        ans.answered_at = utcnow()
        session.add(ans)
        session.commit()
        session.refresh(ans)
    answered = session.exec(
        select(AttemptAnswer.id)
        .where(AttemptAnswer.attempt_id == attempt.id)
        .where(col(AttemptAnswer.selected_option_id).is_not(None))
    ).all()
    return AnswerSaved(
        question_id=q.id,
        option_id=ans.selected_option_id,
        client_seq=ans.client_seq,
        stale=stale,
        answered_count=len(answered),
        remaining_seconds=_remaining(attempt),
        server_time=utcnow(),
    )


@router.post("/attempts/{attempt_id}/submit", response_model=AttemptSummary)
def submit_attempt(session: SessionDep, current_user: CurrentUser, attempt_id: uuid.UUID) -> Any:
    """Nop bai. Goi nhieu lan (hoac trung luc he thong tu thu) van chi co mot ket qua."""
    attempt, exam = _get_own_attempt(session, current_user, attempt_id)
    if attempt.status == AttemptStatus.in_progress:
        attempt = grade_attempt(session, attempt, exam)
    return _summary(attempt, exam)


@router.get("/attempts/{attempt_id}/result", response_model=AttemptResult)
def attempt_result(session: SessionDep, current_user: CurrentUser, attempt_id: uuid.UUID) -> Any:
    attempt, exam = _get_own_attempt(session, current_user, attempt_id)
    if attempt.status != AttemptStatus.submitted:
        raise HTTPException(status_code=409, detail="Bài làm chưa được chấm")
    answers = {a.question_id: a.selected_option_id for a in _answers(session, attempt)}
    questions: list[ReviewQuestion] = []
    by_part: dict[int, dict[str, int]] = {}
    for q in sorted(exam.questions, key=lambda q: q.number):
        opts = sorted(q.options, key=lambda o: o.label)
        sel = answers.get(q.id)
        sel_label = next((o.label for o in opts if o.id == sel), None)
        result = "skipped" if sel_label is None else ("correct" if sel_label == q.correct_label else "wrong")
        stat = by_part.setdefault(q.part_number, {"correct": 0, "wrong": 0, "skipped": 0, "total": 0})
        stat[result] += 1
        stat["total"] += 1
        questions.append(
            ReviewQuestion(
                id=q.id, number=q.number, part_number=q.part_number, group_id=q.group_id, content=q.content,
                options=[ReviewOption(id=o.id, label=o.label, content=o.content,
                                      is_correct=o.label == q.correct_label) for o in opts],
                correct_label=q.correct_label, selected_label=sel_label, result=result,  # type: ignore[arg-type]
                explanation=q.explanation,
            )
        )
    groups = [ReviewGroup(id=g.id, label=g.label, title=g.title, passage_html=g.passage_html)
              for g in sorted(exam.groups, key=lambda g: g.order_index)]
    return AttemptResult(
        **_summary(attempt, exam).model_dump(),
        by_part=[{"part_number": p, **s} for p, s in sorted(by_part.items())],
        groups=groups,
        questions=questions,
    )


@router.get("/me/attempts", response_model=list[AttemptSummary])
def my_attempts(session: SessionDep, current_user: CurrentUser) -> Any:
    rows = session.exec(
        select(Attempt, Exam)
        .join(Exam, col(Exam.id) == col(Attempt.exam_id))
        .where(Attempt.user_id == current_user.id)
        .order_by(col(Attempt.started_at).desc())
    ).all()
    return [_summary(finalize_if_expired(session, a, e), e) for a, e in rows]
