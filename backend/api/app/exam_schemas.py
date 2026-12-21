"""Schema vao/ra cua API de thi (khong phai bang CSDL)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

# ------------------------------------------------------------- giang vien


class ImportIssueOut(BaseModel):
    location: str
    part: int | None = None
    group: str | None = None
    question: int | None = None
    message: str
    fix: str | None = None
    snippet: str | None = None


class ImportErrorDetail(BaseModel):
    """Noi dung 'detail' cua phan hoi 422 khi file Word sai dinh dang."""

    message: str
    errors: list[ImportIssueOut]
    warnings: list[ImportIssueOut]
    summary: dict[str, Any]


class SessionOut(BaseModel):
    id: uuid.UUID
    exam_id: uuid.UUID
    name: str
    start_at: datetime
    end_at: datetime
    is_open: bool
    max_attempts: int
    created_at: datetime
    state: Literal["upcoming", "open", "ended", "closed"] = "open"
    attempt_count: int = 0


class SessionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    start_at: datetime
    end_at: datetime
    max_attempts: int = Field(default=1, ge=1, le=10)

    @model_validator(mode="after")
    def _check_range(self) -> "SessionCreate":
        if self.end_at <= self.start_at:
            raise ValueError("Thời điểm kết thúc phải sau thời điểm bắt đầu")
        return self


class SessionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    start_at: datetime | None = None
    end_at: datetime | None = None
    is_open: bool | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=10)


class ExamListItem(BaseModel):
    id: uuid.UUID
    family_id: uuid.UUID
    version: int
    parent_id: uuid.UUID | None = None
    title: str
    description: str | None = None
    duration_minutes: int
    total_questions: int
    status: str
    source_filename: str | None = None
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None = None
    attempt_count: int = 0
    open_session: SessionOut | None = None
    editable: bool = True  # False khi da co luot thi -> phai tao phien ban moi de sua


class ExamsOut(BaseModel):
    data: list[ExamListItem]
    count: int


class ImportResult(BaseModel):
    ok: bool
    dry_run: bool
    exam: ExamListItem | None = None
    summary: dict[str, Any]
    warnings: list[ImportIssueOut]


class OptionAdmin(BaseModel):
    id: uuid.UUID
    label: str
    content: str


class QuestionAdmin(BaseModel):
    id: uuid.UUID
    number: int
    part_number: int
    group_id: uuid.UUID | None = None
    content: str | None = None
    correct_label: str
    explanation: str | None = None
    shuffle_options: bool
    options: list[OptionAdmin]


class GroupAdmin(BaseModel):
    id: uuid.UUID
    part_number: int
    order_index: int
    label: str
    title: str | None = None
    passage_html: str
    shuffle_questions: bool
    questions: list[QuestionAdmin]


class PartAdmin(BaseModel):
    id: uuid.UUID
    part_number: int
    directions: str | None = None
    shuffle_items: bool
    questions: list[QuestionAdmin] = []  # chi Part 5
    groups: list[GroupAdmin] = []  # Part 6, 7


class AssetOut(BaseModel):
    id: uuid.UUID
    file_name: str
    media_type: str
    size_bytes: int
    url: str
    group_id: uuid.UUID | None = None


class ExamDetail(ExamListItem):
    parts: list[PartAdmin]
    sessions: list[SessionOut]
    assets: list[AssetOut]


class ExamUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=300)


class QuestionUpdate(BaseModel):
    content: str | None = None
    explanation: str | None = Field(default=None, min_length=1)
    correct_label: Literal["A", "B", "C", "D"] | None = None
    shuffle_options: bool | None = None
    options: dict[Literal["A", "B", "C", "D"], str] | None = None


class GroupUpdate(BaseModel):
    title: str | None = None
    passage_html: str | None = Field(default=None, min_length=1)
    shuffle_questions: bool | None = None


class PartUpdate(BaseModel):
    directions: str | None = None
    shuffle_items: bool | None = None


class AttemptAdminItem(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str | None = None
    session_id: uuid.UUID | None = None
    status: str
    started_at: datetime
    submitted_at: datetime | None = None
    auto_submitted: bool
    total_questions: int
    correct_count: int
    wrong_count: int
    skipped_count: int
    score: float


class DashboardOut(BaseModel):
    exam_count: int
    draft_count: int
    published_count: int
    open_session_count: int
    student_count: int
    graded_attempt_count: int
    in_progress_count: int
    recent_exams: list[ExamListItem]


# ------------------------------------------------------------- sinh vien


class StudentExamItem(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None = None
    duration_minutes: int
    total_questions: int
    part_count: int
    session_id: uuid.UUID | None = None
    session_name: str | None = None
    session_end_at: datetime | None = None
    attempts_left: int = 0
    my_attempt_count: int = 0
    best_score: float | None = None
    in_progress_attempt_id: uuid.UUID | None = None


class StudentExamsOut(BaseModel):
    data: list[StudentExamItem]
    count: int
    server_time: datetime


class AttemptSession(BaseModel):
    attempt_id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    status: str
    duration_minutes: int
    total_questions: int
    started_at: datetime
    deadline_at: datetime
    server_time: datetime
    remaining_seconds: int
    # Part -> items (question | group) theo thu tu rieng cua luot; KHONG chua dap an dung / goi y
    parts: list[dict[str, Any]]
    # question_id -> option_id da chon (luu tam tren server)
    answers: dict[str, str]
    # question_id -> client_seq lon nhat server da nhan (de app dong bo lai)
    answer_seq: dict[str, int] = {}


class AnswerIn(BaseModel):
    question_id: uuid.UUID
    option_id: uuid.UUID | None = None  # null = bo chon
    # so thu tu tang dan cua thay doi phia app; thay doi cu hon ban dang luu se bi bo qua
    client_seq: int | None = Field(default=None, ge=0)


class AnswerSaved(BaseModel):
    question_id: uuid.UUID
    option_id: uuid.UUID | None  # gia tri server dang luu (sau khi xu ly)
    client_seq: int
    stale: bool = False  # True: thay doi bi bo qua vi cu hon ban dang luu
    answered_count: int
    remaining_seconds: int
    server_time: datetime


class AttemptSummary(BaseModel):
    attempt_id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    status: str
    started_at: datetime
    deadline_at: datetime
    submitted_at: datetime | None = None
    auto_submitted: bool
    total_questions: int
    correct_count: int
    wrong_count: int
    skipped_count: int
    score: float  # = so cau dung


class ReviewOption(BaseModel):
    id: uuid.UUID
    label: str
    content: str
    is_correct: bool


class ReviewQuestion(BaseModel):
    id: uuid.UUID
    number: int
    part_number: int
    group_id: uuid.UUID | None = None
    content: str | None = None
    options: list[ReviewOption]
    correct_label: str
    selected_label: str | None = None
    result: Literal["correct", "wrong", "skipped"]
    explanation: str | None = None


class ReviewGroup(BaseModel):
    id: uuid.UUID
    label: str
    title: str | None = None
    passage_html: str


class AttemptResult(AttemptSummary):
    by_part: list[dict[str, Any]]
    groups: list[ReviewGroup]
    questions: list[ReviewQuestion]
