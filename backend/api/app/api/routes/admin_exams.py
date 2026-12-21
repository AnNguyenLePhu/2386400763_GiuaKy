"""API danh cho giang vien (superuser): import, xem truoc, chinh sua, phien ban, xuat ban,
ca thi, thong ke. Moi route kiem tra quyen qua get_current_active_superuser (ke ca khi goi
truc tiep bang ID)."""

import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.core.config import settings
from app.docx_importer import parse_docx
from app.exam_models import (
    Attempt,
    AttemptStatus,
    Exam,
    ExamPart,
    ExamSession,
    ExamStatus,
    Question,
    QuestionGroup,
)
from app.exam_schemas import (
    AssetOut,
    AttemptAdminItem,
    DashboardOut,
    ExamDetail,
    ExamListItem,
    ExamsOut,
    ExamUpdate,
    GroupAdmin,
    GroupUpdate,
    ImportErrorDetail,
    ImportResult,
    OptionAdmin,
    PartAdmin,
    PartUpdate,
    QuestionAdmin,
    QuestionUpdate,
    SessionCreate,
    SessionOut,
    SessionUpdate,
)
from app.exam_service import (
    as_utc,
    clone_exam,
    delete_exam,
    exam_has_attempts,
    exam_statistics,
    make_layout,
    open_session_for,
    render_layout,
    save_parsed_exam,
    utcnow,
)
from app.models import Message, User

router = APIRouter(
    prefix="/admin",
    tags=["admin-exams"],
    dependencies=[Depends(get_current_active_superuser)],
)

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
BLANK_SPAN_RE = re.compile(r'class="blank" data-q="(\d+)"')


# ------------------------------------------------------------------ tien ich


def _attempt_counts(session: SessionDep) -> dict[uuid.UUID, int]:
    rows = session.exec(select(Attempt.exam_id, func.count()).group_by(col(Attempt.exam_id))).all()
    return {eid: int(c) for eid, c in rows}


def _session_out(s: ExamSession, attempts: int = 0) -> SessionOut:
    now = utcnow()
    if not s.is_open:
        state = "closed"
    elif now < as_utc(s.start_at):
        state = "upcoming"
    elif now > as_utc(s.end_at):
        state = "ended"
    else:
        state = "open"
    return SessionOut(
        id=s.id, exam_id=s.exam_id, name=s.name, start_at=s.start_at, end_at=s.end_at, is_open=s.is_open,
        max_attempts=s.max_attempts, created_at=s.created_at, state=state, attempt_count=attempts,  # type: ignore[arg-type]
    )


def _list_item(session: SessionDep, exam: Exam, attempts: int | None = None) -> ExamListItem:
    if attempts is None:
        attempts = _attempt_counts(session).get(exam.id, 0)
    open_s = open_session_for(session, exam)
    return ExamListItem(
        id=exam.id, family_id=exam.family_id, version=exam.version, parent_id=exam.parent_id,
        title=exam.title, description=exam.description, duration_minutes=exam.duration_minutes,
        total_questions=exam.total_questions, status=exam.status, source_filename=exam.source_filename,
        created_at=exam.created_at, updated_at=exam.updated_at, published_at=exam.published_at,
        attempt_count=attempts, open_session=_session_out(open_s) if open_s else None,
        editable=attempts == 0,
    )


def _get_exam(session: SessionDep, exam_id: uuid.UUID) -> Exam:
    exam = session.get(Exam, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy đề thi")
    return exam


def _ensure_editable(session: SessionDep, exam: Exam) -> None:
    """Bao toan bai dang thi va ket qua cu: de da co luot thi thi khong sua truc tiep."""
    if exam_has_attempts(session, exam.id):
        raise HTTPException(
            status_code=409,
            detail="Đề đã có sinh viên làm bài. Hãy tạo phiên bản mới để chỉnh sửa (bài đang thi và kết quả cũ được giữ nguyên).",
        )
    if exam.status == ExamStatus.archived:
        raise HTTPException(status_code=409, detail="Đề đã lưu trữ, không thể chỉnh sửa")


def _touch(session: SessionDep, exam: Exam) -> None:
    exam.updated_at = utcnow()
    session.add(exam)


def _question_admin(q: Question) -> QuestionAdmin:
    return QuestionAdmin(
        id=q.id, number=q.number, part_number=q.part_number, group_id=q.group_id, content=q.content,
        correct_label=q.correct_label, explanation=q.explanation, shuffle_options=q.shuffle_options,
        options=[OptionAdmin(id=o.id, label=o.label, content=o.content) for o in sorted(q.options, key=lambda o: o.label)],
    )


def _exam_detail(session: SessionDep, exam: Exam) -> ExamDetail:
    parts: list[PartAdmin] = []
    for part in sorted(exam.parts, key=lambda p: p.part_number):
        pa = PartAdmin(id=part.id, part_number=part.part_number, directions=part.directions,
                       shuffle_items=part.shuffle_items)
        if part.part_number == 5:
            pa.questions = [_question_admin(q) for q in sorted(exam.questions, key=lambda q: q.number)
                            if q.part_number == 5]
        else:
            pa.groups = [
                GroupAdmin(
                    id=g.id, part_number=g.part_number, order_index=g.order_index, label=g.label, title=g.title,
                    passage_html=g.passage_html, shuffle_questions=g.shuffle_questions,
                    questions=[_question_admin(q) for q in sorted(g.questions, key=lambda q: q.number)],
                )
                for g in sorted(exam.groups, key=lambda g: g.order_index)
                if g.part_number == part.part_number
            ]
        parts.append(pa)
    counts = dict(session.exec(
        select(Attempt.session_id, func.count()).where(Attempt.exam_id == exam.id).group_by(col(Attempt.session_id))
    ).all())
    base = _list_item(session, exam)
    return ExamDetail(
        **base.model_dump(),
        parts=parts,
        sessions=[_session_out(s, int(counts.get(s.id, 0))) for s in exam.sessions],
        assets=[AssetOut(id=a.id, file_name=a.file_name, media_type=a.media_type, size_bytes=a.size_bytes,
                         url=a.url, group_id=a.group_id) for a in exam.assets],
    )


def _validate_exam_complete(exam: Exam) -> list[str]:
    """Kiem tra lai toan de truoc khi xuat ban."""
    problems: list[str] = []
    nums = sorted(q.number for q in exam.questions)
    if not nums:
        problems.append("Đề chưa có câu hỏi")
    elif nums != list(range(nums[0], nums[0] + len(nums))):
        problems.append("Số câu không liên tục")
    for q in exam.questions:
        labels = sorted(o.label for o in q.options)
        if labels != ["A", "B", "C", "D"]:
            problems.append(f"Câu {q.number}: phải có đủ 4 lựa chọn A-D")
        if q.correct_label not in labels:
            problems.append(f"Câu {q.number}: đáp án đúng không hợp lệ")
        if not (q.explanation or "").strip():
            problems.append(f"Câu {q.number}: thiếu gợi ý")
        if any(not o.content.strip() for o in q.options):
            problems.append(f"Câu {q.number}: có lựa chọn để trống")
    for g in exam.groups:
        if g.part_number == 6:
            blanks = {int(x) for x in BLANK_SPAN_RE.findall(g.passage_html)}
            for q in g.questions:
                if q.number not in blanks:
                    problems.append(f"Nhóm {g.label}: mất vị trí chỗ trống của câu {q.number}")
    return problems


# ------------------------------------------------------------------ tong quan


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(session: SessionDep) -> Any:
    exams = session.exec(select(Exam).order_by(col(Exam.updated_at).desc())).all()
    counts = _attempt_counts(session)
    students = session.exec(select(func.count()).select_from(User).where(col(User.is_superuser) == False)).one()  # noqa: E712
    graded = session.exec(select(func.count()).select_from(Attempt).where(Attempt.status == AttemptStatus.submitted)).one()
    running = session.exec(select(func.count()).select_from(Attempt).where(Attempt.status == AttemptStatus.in_progress)).one()
    return DashboardOut(
        exam_count=len(exams),
        draft_count=sum(1 for e in exams if e.status == ExamStatus.draft),
        published_count=sum(1 for e in exams if e.status == ExamStatus.published),
        open_session_count=sum(1 for e in exams if open_session_for(session, e) is not None),
        student_count=int(students),
        graded_attempt_count=int(graded),
        in_progress_count=int(running),
        recent_exams=[_list_item(session, e, counts.get(e.id, 0)) for e in exams[:5]],
    )


# ------------------------------------------------------------------ import


@router.get("/tag-guide")
def tag_guide() -> dict[str, Any]:
    """Danh sach the (tags) ma file Word phai dung, kem tien to MSSV hien hanh."""
    sid = settings.STUDENT_ID
    tags = [
        ("EXAM", "Bắt buộc", "Tên đề thi. Thẻ đầu tiên của file."),
        ("DURATION", "Tùy chọn", "Thời gian làm bài (phút, 1-300). Mặc định 75. Đặt trước PART đầu tiên."),
        ("DESCRIPTION", "Tùy chọn", "Mô tả đề, có thể nhiều đoạn."),
        ("PART", "Bắt buộc", "5, 6 hoặc 7, theo thứ tự. Các đoạn không thẻ phía sau là Directions."),
        ("SHUFFLE_Q", "Tùy chọn", "0/1. Ngay sau PART: đảo câu (Part 5) hoặc đảo nguyên nhóm (Part 6/7). Ngay sau GROUP: đảo câu trong nhóm."),
        ("GROUP", "Bắt buộc ở Part 6/7", "Mở nhóm: '131-134 | Tiêu đề'. Phạm vi phải khớp các câu trong nhóm."),
        ("TEXT", "Ít nhất 1 TEXT/IMAGE mỗi nhóm", "Một tài liệu: các đoạn và bảng phía sau, đến thẻ kế tiếp."),
        ("IMAGE", "Tùy chọn", "Một hình ảnh (PNG/JPG/GIF/BMP ≤ 10 MB) trong cùng đoạn hoặc đoạn ngay sau; giá trị là chú thích."),
        ("BLANK_<số>", "Bắt buộc ở Part 6", f"Viết bên trong văn bản TEXT, ví dụ [{sid}_BLANK_131], đánh dấu vị trí chỗ trống."),
        ("Q", "Bắt buộc", "Số câu, liên tục từ 101; đúng phạm vi Part (5: 101-130, 6: 131-146, 7: 147-200)."),
        ("STEM", "Bắt buộc ở Part 5/7", "Nội dung câu hỏi (Part 6 có thể chỉ mang số câu)."),
        ("A", "Bắt buộc", "Lựa chọn A"), ("B", "Bắt buộc", "Lựa chọn B"),
        ("C", "Bắt buộc", "Lựa chọn C"), ("D", "Bắt buộc", "Lựa chọn D"),
        ("KEY", "Bắt buộc", "Đáp án đúng: A, B, C hoặc D (đúng một)."),
        ("HINT", "Bắt buộc", "Gợi ý / giải thích cụ thể."),
        ("SHUFFLE_A", "Tùy chọn", "0/1 cho phép đảo 4 lựa chọn của câu."),
        ("END_Q", "Bắt buộc", "Kết thúc câu hỏi."),
        ("END_GROUP", "Bắt buộc", "Kết thúc nhóm."),
        ("END_EXAM", "Bắt buộc", "Kết thúc đề, thẻ cuối cùng."),
    ]
    return {
        "student_id": sid,
        "rules": [
            "Mỗi thẻ đứng ĐẦU một đoạn Word; giá trị kéo dài đến thẻ kế tiếp.",
            "Không dùng đánh số tự động (numbering) thay cho dữ liệu.",
            f"Đoạn văn bản thật sự bắt đầu bằng '[{sid}_' phải viết '\\[{sid}_' để không bị hiểu là thẻ.",
            "Các mốc [1] [2] [3] [4] trong Part 7 là văn bản thường, không phải thẻ.",
        ],
        "tags": [{"tag": f"[{sid}_{t}]", "required": r, "description": d} for t, r, d in tags],
    }


@router.post(
    "/exams/import",
    response_model=ImportResult,
    responses={422: {"model": dict[str, ImportErrorDetail], "description": "File sai định dạng, không lưu gì"}},
)
async def import_exam(
    session: SessionDep,
    current_user: CurrentUser,
    file: UploadFile = File(...),
    dry_run: bool = False,
) -> Any:
    """Upload file .docx. Validate TOAN BO truoc khi ghi; sai dinh dang -> 422 kem danh sach loi
    va KHONG luu gi. Hop le -> tao ban nhap (draft). dry_run=true: chi kiem tra."""
    name = file.filename or ""
    if not name.lower().endswith(".docx"):
        raise HTTPException(status_code=400, detail="Chỉ chấp nhận file Word .docx")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File quá lớn (tối đa 20 MB)")

    parsed = parse_docx(data, settings.STUDENT_ID)
    warnings = [w.as_dict() for w in parsed.warnings]
    if parsed.errors:
        return JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "message": f"File có {len(parsed.errors)} lỗi định dạng. Không có dữ liệu nào được lưu.",
                    "errors": [e.as_dict() for e in parsed.errors],
                    "warnings": warnings,
                    "summary": parsed.summary(),
                }
            },
        )
    if dry_run:
        return ImportResult(ok=True, dry_run=True, exam=None, summary=parsed.summary(), warnings=warnings)  # type: ignore[arg-type]
    try:
        exam = save_parsed_exam(session, parsed, user_id=current_user.id, filename=name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi lưu đề, đã hủy toàn bộ: {exc}") from exc
    return ImportResult(ok=True, dry_run=False, exam=_list_item(session, exam, 0),
                        summary=parsed.summary(), warnings=warnings)  # type: ignore[arg-type]


# ------------------------------------------------------------------ xem / sua


@router.get("/exams", response_model=ExamsOut)
def list_exams(session: SessionDep) -> Any:
    exams = session.exec(select(Exam).order_by(col(Exam.created_at).desc())).all()
    counts = _attempt_counts(session)
    return ExamsOut(data=[_list_item(session, e, counts.get(e.id, 0)) for e in exams], count=len(exams))


@router.get("/exams/{exam_id}", response_model=ExamDetail)
def get_exam(session: SessionDep, exam_id: uuid.UUID) -> Any:
    return _exam_detail(session, _get_exam(session, exam_id))


@router.get("/exams/{exam_id}/preview")
def preview_exam(session: SessionDep, exam_id: uuid.UUID, seed: int | None = None) -> dict[str, Any]:
    """Xem truoc dung nhu sinh vien thay (seed khac nhau -> thu tu dao khac nhau)."""
    exam = _get_exam(session, exam_id)
    seed = seed if seed is not None else 1
    return {"seed": seed, "parts": render_layout(make_layout(exam, seed), exam)}


@router.patch("/exams/{exam_id}", response_model=ExamDetail)
def update_exam(session: SessionDep, exam_id: uuid.UUID, body: ExamUpdate) -> Any:
    exam = _get_exam(session, exam_id)
    data = body.model_dump(exclude_unset=True)
    if "duration_minutes" in data or "title" in data:
        _ensure_editable(session, exam)
    exam.sqlmodel_update(data)
    _touch(session, exam)
    session.commit()
    session.refresh(exam)
    return _exam_detail(session, exam)


@router.patch("/questions/{question_id}", response_model=QuestionAdmin)
def update_question(session: SessionDep, question_id: uuid.UUID, body: QuestionUpdate) -> Any:
    q = session.get(Question, question_id)
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi")
    exam = _get_exam(session, q.exam_id)
    _ensure_editable(session, exam)
    data = body.model_dump(exclude_unset=True)
    options = data.pop("options", None)
    if "content" in data and q.part_number in (5, 7) and not (data["content"] or "").strip():
        raise HTTPException(status_code=422, detail=f"Câu {q.number}: nội dung câu hỏi không được để trống")
    if "explanation" in data and not (data["explanation"] or "").strip():
        raise HTTPException(status_code=422, detail=f"Câu {q.number}: gợi ý không được để trống")
    q.sqlmodel_update(data)
    if options:
        for o in q.options:
            if o.label in options:
                text = (options[o.label] or "").strip()
                if not text:
                    raise HTTPException(status_code=422, detail=f"Lựa chọn ({o.label}) không được để trống")
                o.content = text
                session.add(o)
    session.add(q)
    _touch(session, exam)
    session.commit()
    session.refresh(q)
    return _question_admin(q)


@router.patch("/groups/{group_id}", response_model=Message)
def update_group(session: SessionDep, group_id: uuid.UUID, body: GroupUpdate) -> Any:
    g = session.get(QuestionGroup, group_id)
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm câu hỏi")
    exam = _get_exam(session, g.exam_id)
    _ensure_editable(session, exam)
    data = body.model_dump(exclude_unset=True)
    if "passage_html" in data and g.part_number == 6:
        blanks = {int(x) for x in BLANK_SPAN_RE.findall(data["passage_html"] or "")}
        missing = [q.number for q in g.questions if q.number not in blanks]
        if missing:
            raise HTTPException(
                status_code=422,
                detail=f"Bài đọc phải giữ vị trí chỗ trống của câu {', '.join(map(str, missing))}",
            )
    g.sqlmodel_update(data)
    session.add(g)
    _touch(session, exam)
    session.commit()
    return Message(message="Đã cập nhật tài liệu của nhóm")


@router.patch("/parts/{part_id}", response_model=Message)
def update_part(session: SessionDep, part_id: uuid.UUID, body: PartUpdate) -> Any:
    p = session.get(ExamPart, part_id)
    if not p:
        raise HTTPException(status_code=404, detail="Không tìm thấy Part")
    exam = _get_exam(session, p.exam_id)
    _ensure_editable(session, exam)
    p.sqlmodel_update(body.model_dump(exclude_unset=True))
    session.add(p)
    _touch(session, exam)
    session.commit()
    return Message(message="Đã cập nhật Part")


@router.post("/exams/{exam_id}/versions", response_model=ExamListItem)
def new_version(session: SessionDep, current_user: CurrentUser, exam_id: uuid.UUID) -> Any:
    """Tao phien ban moi (ban nhap) tu de hien tai de chinh sua an toan."""
    src = _get_exam(session, exam_id)
    return _list_item(session, clone_exam(session, src, user_id=current_user.id), 0)


# ------------------------------------------------------------------ xuat ban


@router.post("/exams/{exam_id}/publish", response_model=ExamListItem)
def publish_exam(session: SessionDep, exam_id: uuid.UUID) -> Any:
    exam = _get_exam(session, exam_id)
    if exam.status == ExamStatus.archived:
        raise HTTPException(status_code=409, detail="Đề đã lưu trữ")
    problems = _validate_exam_complete(exam)
    if problems:
        raise HTTPException(status_code=422, detail={"message": "Đề chưa hợp lệ để xuất bản", "errors": problems})
    # phien ban cu cung ho -> luu tru, dong ca (bai dang lam van tiep tuc den het gio)
    for other in session.exec(
        select(Exam).where(Exam.family_id == exam.family_id).where(Exam.id != exam.id)
        .where(Exam.status == ExamStatus.published)
    ).all():
        other.status = ExamStatus.archived
        for s in other.sessions:
            s.is_open = False
            session.add(s)
        session.add(other)
    exam.status = ExamStatus.published
    exam.published_at = utcnow()
    _touch(session, exam)
    session.commit()
    session.refresh(exam)
    return _list_item(session, exam)


@router.post("/exams/{exam_id}/unpublish", response_model=ExamListItem)
def unpublish_exam(session: SessionDep, exam_id: uuid.UUID) -> Any:
    """Thu hoi xuat ban: dong moi ca thi; de ve ban nhap (neu chua ai thi) hoac luu tru."""
    exam = _get_exam(session, exam_id)
    for s in exam.sessions:
        s.is_open = False
        session.add(s)
    exam.status = ExamStatus.archived if exam_has_attempts(session, exam.id) else ExamStatus.draft
    _touch(session, exam)
    session.commit()
    session.refresh(exam)
    return _list_item(session, exam)


@router.delete("/exams/{exam_id}", response_model=Message)
def remove_exam(session: SessionDep, exam_id: uuid.UUID) -> Any:
    exam = _get_exam(session, exam_id)
    if exam.status == ExamStatus.published or exam_has_attempts(session, exam.id):
        raise HTTPException(status_code=409, detail="Không thể xóa đề đang xuất bản hoặc đã có bài làm")
    delete_exam(session, exam)
    return Message(message="Đã xóa đề thi")


# ------------------------------------------------------------------ ca thi


@router.get("/exams/{exam_id}/sessions", response_model=list[SessionOut])
def list_sessions(session: SessionDep, exam_id: uuid.UUID) -> Any:
    return _exam_detail(session, _get_exam(session, exam_id)).sessions


@router.post("/exams/{exam_id}/sessions", response_model=SessionOut)
def create_session(session: SessionDep, exam_id: uuid.UUID, body: SessionCreate) -> Any:
    exam = _get_exam(session, exam_id)
    if exam.status != ExamStatus.published:
        raise HTTPException(status_code=409, detail="Chỉ mở ca thi cho đề đã xuất bản")
    s = ExamSession(exam_id=exam.id, name=body.name, start_at=body.start_at, end_at=body.end_at,
                    max_attempts=body.max_attempts, is_open=True)
    session.add(s)
    session.commit()
    session.refresh(s)
    return _session_out(s)


@router.patch("/sessions/{session_id}", response_model=SessionOut)
def update_session(session: SessionDep, session_id: uuid.UUID, body: SessionUpdate) -> Any:
    s = session.get(ExamSession, session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Không tìm thấy ca thi")
    data = body.model_dump(exclude_unset=True)
    start = data.get("start_at", s.start_at)
    end = data.get("end_at", s.end_at)
    if as_utc(end) <= as_utc(start):
        raise HTTPException(status_code=422, detail="Thời điểm kết thúc phải sau thời điểm bắt đầu")
    if data.get("is_open"):
        exam = _get_exam(session, s.exam_id)
        if exam.status != ExamStatus.published:
            raise HTTPException(status_code=409, detail="Đề chưa xuất bản")
    s.sqlmodel_update(data)
    session.add(s)
    session.commit()
    session.refresh(s)
    return _session_out(s)


# ------------------------------------------------------------------ thong ke


@router.get("/exams/{exam_id}/stats")
def get_stats(session: SessionDep, exam_id: uuid.UUID) -> dict[str, Any]:
    return exam_statistics(session, _get_exam(session, exam_id))


@router.get("/exams/{exam_id}/attempts", response_model=list[AttemptAdminItem])
def list_attempts(session: SessionDep, exam_id: uuid.UUID) -> Any:
    _get_exam(session, exam_id)
    rows = session.exec(
        select(Attempt, User)
        .join(User, col(User.id) == col(Attempt.user_id))
        .where(Attempt.exam_id == exam_id)
        .order_by(col(Attempt.started_at).desc())
    ).all()
    return [
        AttemptAdminItem(
            id=a.id, user_id=u.id, email=u.email, full_name=u.full_name, session_id=a.session_id,
            status=a.status, started_at=a.started_at, submitted_at=a.submitted_at,
            auto_submitted=a.auto_submitted, total_questions=a.total_questions, correct_count=a.correct_count,
            wrong_count=a.wrong_count, skipped_count=a.skipped_count, score=a.score,
        )
        for a, u in rows
    ]
