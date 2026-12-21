"""Nghiep vu de thi: luu de, phien ban, ca thi, hoan vi theo luot, cham diem, tu thu bai, thong ke."""

from __future__ import annotations

import json
import random
import shutil
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import update
from sqlmodel import Session, col, delete, select

from app.docx_importer import IMG_PLACEHOLDER, ParsedExam, ParsedGroup, ParsedQuestion
from app.exam_models import (
    Attempt,
    AttemptAnswer,
    AttemptStatus,
    Exam,
    ExamAsset,
    ExamPart,
    ExamSession,
    ExamStatus,
    Question,
    QuestionGroup,
    QuestionOption,
)

MEDIA_ROOT = Path(__file__).resolve().parent.parent / "media"
MEDIA_URL = "/media"
# Do tre mang cho phep khi luu dap an / nop bai sat gio (giay)
GRACE_SECONDS = 5


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# ------------------------------------------------------------------ luu de


def save_parsed_exam(
    session: Session, parsed: ParsedExam, *, user_id: uuid.UUID, filename: str | None
) -> Exam:
    """Luu toan bo de trong MOT transaction. Bat ky loi nao: rollback va xoa anh da ghi."""
    assert not parsed.errors, "Chi luu khi file khong co loi"
    exam_id = uuid.uuid4()
    media_dir = MEDIA_ROOT / "exams" / str(exam_id)
    try:
        image_urls: dict[int, str] = {}
        exam = Exam(
            id=exam_id,
            family_id=exam_id,
            version=1,
            title=parsed.title or "Đề thi",
            description=parsed.description,
            duration_minutes=parsed.duration_minutes,
            total_questions=len(parsed.questions),
            status=ExamStatus.draft,
            source_filename=filename,
            created_by_id=user_id,
        )
        session.add(exam)
        session.flush()

        if parsed.images:
            media_dir.mkdir(parents=True, exist_ok=True)
            for img in parsed.images:
                name = f"img_{img.index + 1:03d}.{img.ext}"
                (media_dir / name).write_bytes(img.data)
                image_urls[img.index] = f"{MEDIA_URL}/exams/{exam_id}/{name}"

        group_ids: dict[str, uuid.UUID] = {}
        group_order = 0
        for part in parsed.parts:
            session.add(
                ExamPart(exam_id=exam_id, part_number=part.number, directions=part.directions,
                         shuffle_items=part.shuffle_items)
            )
            for item in part.items:
                if isinstance(item, ParsedGroup):
                    group_order += 1
                    passage = "\n".join(x for x in item.passage_html if x)
                    for idx, url in image_urls.items():
                        passage = passage.replace(
                            IMG_PLACEHOLDER % idx, f'<img src="{url}" alt="Hình {idx + 1}">'
                        )
                    group = QuestionGroup(
                        exam_id=exam_id,
                        part_number=part.number,
                        order_index=group_order,
                        label=item.label,
                        first_number=item.start or 0,
                        last_number=item.end or 0,
                        title=item.title,
                        passage_html=passage,
                        shuffle_questions=item.shuffle_questions,
                    )
                    session.add(group)
                    session.flush()
                    group_ids[item.label] = group.id
                    for pq in item.questions:
                        _add_question(session, exam_id, pq, group.id)
                else:
                    _add_question(session, exam_id, item, None)
        for img in parsed.images:
            session.add(
                ExamAsset(
                    exam_id=exam_id,
                    group_id=group_ids.get(img.group_label or ""),
                    file_name=f"img_{img.index + 1:03d}.{img.ext}",
                    media_type=img.media_type,
                    size_bytes=len(img.data),
                    url=image_urls[img.index],
                )
            )
        session.commit()
        session.refresh(exam)
        return exam
    except Exception:
        session.rollback()
        shutil.rmtree(media_dir, ignore_errors=True)
        raise


def _add_question(session: Session, exam_id: uuid.UUID, pq: ParsedQuestion, group_id: uuid.UUID | None) -> None:
    q = Question(
        exam_id=exam_id,
        group_id=group_id,
        part_number=pq.part_number,
        number=pq.number,
        content=pq.content or None,
        correct_label=pq.answer or "A",
        explanation=pq.hint,
        shuffle_options=pq.shuffle_options,
    )
    session.add(q)
    session.flush()
    for label in ("A", "B", "C", "D"):
        session.add(QuestionOption(question_id=q.id, label=label, content=pq.options[label]))


def exam_has_attempts(session: Session, exam_id: uuid.UUID) -> bool:
    return session.exec(select(Attempt.id).where(Attempt.exam_id == exam_id)).first() is not None


def clone_exam(session: Session, src: Exam, *, user_id: uuid.UUID) -> Exam:
    """Tao phien ban moi (ban nhap) cua de de chinh sua ma khong anh huong bai dang thi /
    ket qua cu (cac luot thi van tro toi phien ban cu)."""
    latest = session.exec(
        select(Exam).where(Exam.family_id == src.family_id).order_by(col(Exam.version).desc())
    ).first()
    new_id = uuid.uuid4()
    new = Exam(
        id=new_id,
        family_id=src.family_id,
        version=(latest.version if latest else src.version) + 1,
        parent_id=src.id,
        title=src.title,
        description=src.description,
        duration_minutes=src.duration_minutes,
        total_questions=src.total_questions,
        status=ExamStatus.draft,
        source_filename=src.source_filename,
        created_by_id=user_id,
    )
    session.add(new)
    session.flush()
    # sao chep anh sang thu muc rieng cua phien ban moi
    src_dir = MEDIA_ROOT / "exams" / str(src.id)
    dst_dir = MEDIA_ROOT / "exams" / str(new_id)
    old_prefix = f"{MEDIA_URL}/exams/{src.id}/"
    new_prefix = f"{MEDIA_URL}/exams/{new_id}/"
    try:
        if src_dir.exists():
            shutil.copytree(src_dir, dst_dir)
        for p in src.parts:
            session.add(ExamPart(exam_id=new_id, part_number=p.part_number, directions=p.directions,
                                 shuffle_items=p.shuffle_items))
        gmap: dict[uuid.UUID, uuid.UUID] = {}
        for g in src.groups:
            ng = QuestionGroup(
                exam_id=new_id, part_number=g.part_number, order_index=g.order_index, label=g.label,
                first_number=g.first_number, last_number=g.last_number, title=g.title,
                passage_html=g.passage_html.replace(old_prefix, new_prefix),
                shuffle_questions=g.shuffle_questions,
            )
            session.add(ng)
            session.flush()
            gmap[g.id] = ng.id
        for q in src.questions:
            nq = Question(
                exam_id=new_id, group_id=gmap.get(q.group_id) if q.group_id else None,
                part_number=q.part_number, number=q.number, content=q.content,
                correct_label=q.correct_label, explanation=q.explanation, shuffle_options=q.shuffle_options,
            )
            session.add(nq)
            session.flush()
            for o in q.options:
                session.add(QuestionOption(question_id=nq.id, label=o.label, content=o.content))
        for a in src.assets:
            session.add(ExamAsset(
                exam_id=new_id, group_id=gmap.get(a.group_id) if a.group_id else None,
                file_name=a.file_name, media_type=a.media_type, size_bytes=a.size_bytes,
                url=a.url.replace(old_prefix, new_prefix),
            ))
        session.commit()
    except Exception:
        session.rollback()
        shutil.rmtree(dst_dir, ignore_errors=True)
        raise
    session.refresh(new)
    return new


def delete_exam(session: Session, exam: Exam) -> None:
    """Xoa theo thu tu de khong vi pham cac khoa ngoai NO ACTION cua SQL Server."""
    attempt_ids = select(Attempt.id).where(Attempt.exam_id == exam.id)
    session.exec(delete(AttemptAnswer).where(col(AttemptAnswer.attempt_id).in_(attempt_ids)))  # type: ignore[call-overload]
    session.exec(delete(Attempt).where(col(Attempt.exam_id) == exam.id))  # type: ignore[call-overload]
    session.exec(delete(ExamSession).where(col(ExamSession.exam_id) == exam.id))  # type: ignore[call-overload]
    session.exec(delete(ExamAsset).where(col(ExamAsset.exam_id) == exam.id))  # type: ignore[call-overload]
    question_ids = select(Question.id).where(Question.exam_id == exam.id)
    session.exec(delete(QuestionOption).where(col(QuestionOption.question_id).in_(question_ids)))  # type: ignore[call-overload]
    session.exec(delete(Question).where(col(Question.exam_id) == exam.id))  # type: ignore[call-overload]
    session.exec(delete(QuestionGroup).where(col(QuestionGroup.exam_id) == exam.id))  # type: ignore[call-overload]
    session.exec(delete(ExamPart).where(col(ExamPart.exam_id) == exam.id))  # type: ignore[call-overload]
    session.exec(update(Exam).where(col(Exam.parent_id) == exam.id).values(parent_id=None))  # type: ignore[call-overload]
    exam_id = exam.id
    session.delete(exam)
    session.commit()
    shutil.rmtree(MEDIA_ROOT / "exams" / str(exam_id), ignore_errors=True)


# ------------------------------------------------------------------ ca thi


def open_session_for(session: Session, exam: Exam, now: datetime | None = None) -> ExamSession | None:
    """Ca thi dang mo (is_open va now nam trong [start_at, end_at]) cua de da xuat ban."""
    if exam.status != ExamStatus.published:
        return None
    now = now or utcnow()
    for s in sorted(exam.sessions, key=lambda s: as_utc(s.start_at)):
        if s.is_open and as_utc(s.start_at) <= now <= as_utc(s.end_at):
            return s
    return None


# ------------------------------------------------------------------ hoan vi theo luot thi


def make_layout(exam: Exam, seed: int) -> dict[str, Any]:
    """Thu tu cau / nhom / lua chon cho mot luot thi (chi ID). Duoc luu vao Attempt.layout_json.
    Chi dao cau doc lap (Part 5) hoac nguyen nhom khi co cho phep; thu tu tai lieu va lien ket
    so cau goc / cho trong duoc giu nguyen."""
    rng = random.Random(seed)
    parts_out: list[dict[str, Any]] = []
    for part in sorted(exam.parts, key=lambda p: p.part_number):
        items: list[dict[str, Any]] = []
        if part.part_number == 5:
            qs = sorted((q for q in exam.questions if q.part_number == 5 and q.group_id is None),
                        key=lambda q: q.number)
            if part.shuffle_items:
                rng.shuffle(qs)
            items = [{"q": str(q.id), "o": _option_order(q, rng)} for q in qs]
        else:
            groups = sorted((g for g in exam.groups if g.part_number == part.part_number),
                            key=lambda g: g.order_index)
            if part.shuffle_items:
                rng.shuffle(groups)
            for g in groups:
                gqs = sorted(g.questions, key=lambda q: q.number)
                if g.shuffle_questions:
                    rng.shuffle(gqs)
                items.append({"g": str(g.id), "qs": [{"q": str(q.id), "o": _option_order(q, rng)} for q in gqs]})
        parts_out.append({"part_number": part.part_number, "items": items})
    return {"seed": seed, "parts": parts_out}


def _option_order(q: Question, rng: random.Random) -> list[str]:
    opts = sorted(q.options, key=lambda o: o.label)
    if q.shuffle_options:
        rng.shuffle(opts)
    return [str(o.id) for o in opts]


def attempt_layout(attempt: Attempt, exam: Exam) -> dict[str, Any]:
    if attempt.layout_json:
        return json.loads(attempt.layout_json)
    return make_layout(exam, attempt.shuffle_seed)  # du lieu cu chua luu layout


def render_layout(layout: dict[str, Any], exam: Exam) -> list[dict[str, Any]]:
    """Dung noi dung hien thi tu layout. KHONG chua dap an dung hay goi y."""
    qmap = {str(q.id): q for q in exam.questions}
    gmap = {str(g.id): g for g in exam.groups}
    pmap = {p.part_number: p for p in exam.parts}
    out: list[dict[str, Any]] = []
    for part in layout["parts"]:
        p = pmap.get(part["part_number"])
        items: list[dict[str, Any]] = []
        for item in part["items"]:
            if "q" in item:
                items.append({"type": "question", "question": _question_view(qmap[item["q"]], item["o"])})
            else:
                g = gmap[item["g"]]
                items.append({
                    "type": "group",
                    "group": {
                        "id": str(g.id),
                        "label": g.label,
                        "title": g.title,
                        "passage_html": g.passage_html,
                        "questions": [_question_view(qmap[x["q"]], x["o"]) for x in item["qs"]],
                    },
                })
        out.append({"part_number": part["part_number"], "directions": p.directions if p else None, "items": items})
    return out


def _question_view(q: Question, order: list[str]) -> dict[str, Any]:
    by_id = {str(o.id): o for o in q.options}
    return {
        "id": str(q.id),
        "number": q.number,
        "part_number": q.part_number,
        "content": q.content,
        # nhan A-D hien thi theo vi tri moi; option_id (goc) moi la gia tri gui len server
        "options": [
            {"id": oid, "display_label": "ABCD"[i], "content": by_id[oid].content}
            for i, oid in enumerate(order) if oid in by_id
        ],
    }


# ------------------------------------------------------------------ cham diem


def grade_attempt(session: Session, attempt: Attempt, exam: Exam, *, auto: bool = False,
                  now: datetime | None = None) -> Attempt:
    """Cham bai dung MOT lan. Chuyen trang thai in_progress -> grading bang mot cau UPDATE co
    dieu kien, nen nop nhieu lan hoac nop dung luc het gio (tu thu) chi tao mot ket qua."""
    claimed = session.exec(  # type: ignore[call-overload]
        update(Attempt)
        .where(col(Attempt.id) == attempt.id)
        .where(col(Attempt.status) == AttemptStatus.in_progress)
        .values(status=AttemptStatus.grading)
    )
    session.commit()
    if claimed.rowcount != 1:
        session.refresh(attempt)
        return attempt  # da / dang duoc cham boi yeu cau khac

    correct_option: dict[uuid.UUID, uuid.UUID] = {}
    for q in exam.questions:
        for o in q.options:
            if o.label == q.correct_label:
                correct_option[q.id] = o.id
    answers = session.exec(select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)).all()
    correct = wrong = 0
    answered: set[uuid.UUID] = set()
    for a in answers:
        if a.selected_option_id is None:
            a.is_correct = None
        else:
            answered.add(a.question_id)
            a.is_correct = correct_option.get(a.question_id) == a.selected_option_id
            correct += 1 if a.is_correct else 0
            wrong += 0 if a.is_correct else 1
        session.add(a)
    total = len(exam.questions)
    session.refresh(attempt)
    attempt.total_questions = total
    attempt.correct_count = correct
    attempt.wrong_count = wrong
    attempt.skipped_count = total - len(answered)
    attempt.score = float(correct)  # so cau dung / total (mac dinh /100), khong quy doi diem TOEIC
    attempt.status = AttemptStatus.submitted
    attempt.auto_submitted = auto
    now = now or utcnow()
    deadline = as_utc(attempt.deadline_at)
    attempt.submitted_at = min(now, deadline) if auto else now
    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    return attempt


def is_expired(attempt: Attempt, now: datetime | None = None) -> bool:
    now = now or utcnow()
    return now > as_utc(attempt.deadline_at) + timedelta(seconds=GRACE_SECONDS)


def finalize_if_expired(session: Session, attempt: Attempt, exam: Exam, now: datetime | None = None) -> Attempt:
    """Tu dong thu bai khi het gio (ke ca khi app da dong)."""
    if attempt.status == AttemptStatus.in_progress and is_expired(attempt, now):
        return grade_attempt(session, attempt, exam, auto=True, now=now)
    return attempt


def finalize_expired_attempts(session: Session, now: datetime | None = None) -> int:
    """Chay dinh ky phia server (xem app/main.py): thu tat ca bai da qua han."""
    now = now or utcnow()
    limit = now - timedelta(seconds=GRACE_SECONDS)
    rows = session.exec(
        select(Attempt)
        .where(Attempt.status == AttemptStatus.in_progress)
        .where(col(Attempt.deadline_at) < limit)
    ).all()
    done = 0
    for a in rows:
        exam = session.get(Exam, a.exam_id)
        if exam is not None:
            grade_attempt(session, a, exam, auto=True, now=now)
            done += 1
    return done


# ------------------------------------------------------------------ thong ke

STATS_RULES = [
    "Chỉ tính các lượt đã chấm (đã nộp hoặc hệ thống tự thu) của đúng phiên bản đề này.",
    "Điểm = số câu đúng / tổng số câu (mặc định /100), không quy đổi thang điểm TOEIC.",
    "Số lượt đã chấm và điểm trung bình tính trên MỌI lượt, kể cả thi lại.",
    "Top câu sai: mỗi câu đếm số SINH VIÊN PHÂN BIỆT có ít nhất một lượt chọn sai câu đó; "
    "một sinh viên thi lại và sai nhiều lần vẫn chỉ tính 1.",
    "Câu bỏ qua (không chọn đáp án) không tính là sai.",
    "Đồng hạng: cùng số sinh viên sai thì cùng hạng; trong cùng hạng câu có số nhỏ hơn đứng trước; "
    "nếu hạng cuối của Top 10 có nhiều câu đồng hạng thì liệt kê đủ các câu đó.",
    "Câu hỏi được nhận diện theo ID gốc, nên việc đảo thứ tự câu / đáp án không làm gộp sai; "
    "mỗi phiên bản đề có thống kê riêng.",
]


def exam_statistics(session: Session, exam: Exam, top: int = 10) -> dict[str, Any]:
    attempts = session.exec(
        select(Attempt).where(Attempt.exam_id == exam.id).where(Attempt.status == AttemptStatus.submitted)
    ).all()
    n = len(attempts)
    scores = [a.correct_count for a in attempts]
    students = {a.user_id for a in attempts}
    total = exam.total_questions or 1

    rows = session.exec(
        select(AttemptAnswer.question_id, Attempt.user_id, AttemptAnswer.is_correct)
        .join(Attempt, col(Attempt.id) == col(AttemptAnswer.attempt_id))
        .where(Attempt.exam_id == exam.id)
        .where(Attempt.status == AttemptStatus.submitted)
        .where(col(AttemptAnswer.selected_option_id).is_not(None))
    ).all()
    wrong_students: dict[uuid.UUID, set[uuid.UUID]] = {}
    wrong_answers: dict[uuid.UUID, int] = {}
    answered_students: dict[uuid.UUID, set[uuid.UUID]] = {}
    for qid, uid, ok in rows:
        answered_students.setdefault(qid, set()).add(uid)
        if ok is False:
            wrong_students.setdefault(qid, set()).add(uid)
            wrong_answers[qid] = wrong_answers.get(qid, 0) + 1

    ranking = []
    for q in exam.questions:
        ws = len(wrong_students.get(q.id, set()))
        if ws == 0:
            continue
        ranking.append({
            "question_id": str(q.id),
            "number": q.number,
            "part_number": q.part_number,
            "content": q.content,
            "correct_label": q.correct_label,
            "wrong_students": ws,
            "wrong_answers": wrong_answers.get(q.id, 0),
            "answered_students": len(answered_students.get(q.id, set())),
            "wrong_rate": round(ws / len(students), 4) if students else 0,
        })
    ranking.sort(key=lambda x: (-x["wrong_students"], x["number"]))
    top_wrong: list[dict[str, Any]] = []
    rank = 0
    prev = None
    for i, row in enumerate(ranking, start=1):
        if row["wrong_students"] != prev:
            rank = i
            prev = row["wrong_students"]
        if rank > top:  # hang theo kieu thi dau (1, 2, 2, 4): dong hang o hang 10 van duoc giu
            break
        top_wrong.append({**row, "rank": rank})

    dist = [0] * 11  # pho diem theo khoang 10% so cau dung
    for s in scores:
        dist[min(10, int(s * 10 / total))] += 1
    return {
        "exam_id": str(exam.id),
        "title": exam.title,
        "version": exam.version,
        "total_questions": exam.total_questions,
        "attempt_count": n,
        "student_count": len(students),
        "average_score": round(sum(scores) / n, 2) if n else None,
        "max_score": max(scores) if scores else None,
        "min_score": min(scores) if scores else None,
        "score_distribution": [
            {"from_percent": i * 10, "to_percent": min(100, i * 10 + 9), "count": c} for i, c in enumerate(dist)
        ],
        "top_wrong_questions": top_wrong,
        "rules": STATS_RULES,
    }
