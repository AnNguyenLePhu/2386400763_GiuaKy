"""Mo hinh CSDL (Microsoft SQL Server) cho ung dung thi TOEIC Reading.

So do quan he (chi tiet: tai lieu ERD trong ho so nop bai):

    User 1---n Exam (created_by)            giang vien tao de
    Exam 1---n Exam (parent)                 phien ban: sua de da xuat ban -> tao ban moi
    Exam 1---n ExamPart                      Part 5 / 6 / 7, co co hoan vi
    Exam 1---n QuestionGroup                 nhom bai doc Part 6/7
    Exam 1---n ExamAsset                     hinh anh nhung trong de
    Exam 1---n Question                      cau 101..200 (Part 5 khong thuoc nhom)
    QuestionGroup 1---n Question
    Question 1---n QuestionOption            A, B, C, D (thu tu goc)
    Exam 1---n ExamSession                   ca thi do giang vien mo / dong
    ExamSession 1---n Attempt n---1 User     luot lam bai cua sinh vien
    Attempt 1---n AttemptAnswer n---1 Question / QuestionOption

Luu y SQL Server: khong cho phep nhieu duong ON DELETE CASCADE toi cung mot bang
(loi "multiple cascade paths"), nen chi mot duong duoc CASCADE, cac khoa ngoai con lai
la NO ACTION va viec xoa de duoc thuc hien theo thu tu trong app/exam_service.py.
Moi cot van ban dung NVARCHAR (Unicode/UnicodeText); moi thoi diem luu UTC (datetimeoffset).
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import DateTime, Index, Unicode, UnicodeText, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel


def _now() -> datetime:
    return datetime.now(UTC)


class ExamStatus(StrEnum):
    draft = "draft"  # vua import / dang chinh sua, sinh vien khong thay
    published = "published"  # da xuat ban, co the mo ca thi
    archived = "archived"  # da co phien ban moi thay the hoac giang vien luu tru


class AttemptStatus(StrEnum):
    in_progress = "in_progress"
    grading = "grading"  # trang thai trung gian de chong nop kep (xem exam_service.grade_attempt)
    submitted = "submitted"


# ---------------------------------------------------------------- De thi


class Exam(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("family_id", "version", name="uq_exam_family_version"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # family_id: id cua phien ban dau tien; cac phien ban sau dung chung family_id
    family_id: uuid.UUID = Field(index=True)
    version: int = 1
    parent_id: uuid.UUID | None = Field(default=None, foreign_key="exam.id")  # NO ACTION
    title: str = Field(max_length=255, sa_type=Unicode(255))
    description: str | None = Field(default=None, sa_type=UnicodeText)
    duration_minutes: int = 75
    total_questions: int = 0
    status: str = Field(default=ExamStatus.draft, max_length=20, index=True)
    source_filename: str | None = Field(default=None, max_length=255, sa_type=Unicode(255))
    created_by_id: uuid.UUID | None = Field(default=None, foreign_key="user.id")  # NO ACTION
    created_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))  # type: ignore
    updated_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))  # type: ignore
    published_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))  # type: ignore

    parts: list["ExamPart"] = Relationship(
        back_populates="exam",
        cascade_delete=True,
        sa_relationship_kwargs={"order_by": "ExamPart.part_number"},
    )
    groups: list["QuestionGroup"] = Relationship(
        back_populates="exam",
        cascade_delete=True,
        sa_relationship_kwargs={"order_by": "QuestionGroup.order_index"},
    )
    questions: list["Question"] = Relationship(
        back_populates="exam",
        cascade_delete=True,
        sa_relationship_kwargs={"order_by": "Question.number"},
    )
    assets: list["ExamAsset"] = Relationship(back_populates="exam", cascade_delete=True)
    sessions: list["ExamSession"] = Relationship(
        back_populates="exam",
        cascade_delete=True,
        sa_relationship_kwargs={"order_by": "ExamSession.start_at"},
    )


class ExamPart(SQLModel, table=True):
    """Mot phan thi. shuffle_items: Part 5 -> hoan vi cac cau; Part 6/7 -> hoan vi nguyen nhom."""

    __table_args__ = (UniqueConstraint("exam_id", "part_number"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exam_id: uuid.UUID = Field(foreign_key="exam.id", ondelete="CASCADE", index=True)
    part_number: int
    directions: str | None = Field(default=None, sa_type=UnicodeText)
    shuffle_items: bool = False

    exam: Exam | None = Relationship(back_populates="parts")


class QuestionGroup(SQLModel, table=True):
    """Nhom cau dung chung tai lieu (Part 6, Part 7).
    passage_html: tai lieu da chuyen sang HTML don gian (p, b, i, u, table, img, span.blank).
    Cho trong Part 6 duoc giu nguyen vi tri bang <span class="blank" data-q="131">."""

    __table_args__ = (UniqueConstraint("exam_id", "label"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exam_id: uuid.UUID = Field(foreign_key="exam.id", ondelete="CASCADE", index=True)
    part_number: int
    order_index: int
    label: str = Field(max_length=50)  # vd "131-134"
    first_number: int = 0
    last_number: int = 0
    title: str | None = Field(default=None, max_length=255, sa_type=Unicode(255))
    passage_html: str = Field(sa_type=UnicodeText)
    shuffle_questions: bool = False

    exam: Exam | None = Relationship(back_populates="groups")
    questions: list["Question"] = Relationship(
        back_populates="group",
        sa_relationship_kwargs={"order_by": "Question.number"},
    )


class ExamAsset(SQLModel, table=True):
    """Hinh anh lay tu file Word (dung quan he anh r:embed), luu tai media/exams/<exam_id>/."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exam_id: uuid.UUID = Field(foreign_key="exam.id", ondelete="CASCADE", index=True)
    group_id: uuid.UUID | None = Field(default=None, foreign_key="questiongroup.id")  # NO ACTION
    file_name: str = Field(max_length=100)
    media_type: str = Field(max_length=50)
    size_bytes: int = 0
    url: str = Field(max_length=255)

    exam: Exam | None = Relationship(back_populates="assets")


class Question(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("exam_id", "number"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exam_id: uuid.UUID = Field(foreign_key="exam.id", ondelete="CASCADE", index=True)
    # NO ACTION: tranh nhieu duong cascade (Exam -> Group -> Question)
    group_id: uuid.UUID | None = Field(default=None, foreign_key="questiongroup.id", index=True)
    part_number: int
    number: int  # so cau goc trong de: 101..200
    content: str | None = Field(default=None, sa_type=UnicodeText)  # STEM (Part 6 co the trong)
    correct_label: str = Field(max_length=1)  # KEY theo nhan goc A-D
    explanation: str | None = Field(default=None, sa_type=UnicodeText)  # HINT
    shuffle_options: bool = False

    exam: Exam | None = Relationship(back_populates="questions")
    group: QuestionGroup | None = Relationship(back_populates="questions")
    options: list["QuestionOption"] = Relationship(
        back_populates="question",
        cascade_delete=True,
        sa_relationship_kwargs={"order_by": "QuestionOption.label"},
    )


class QuestionOption(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("question_id", "label"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    question_id: uuid.UUID = Field(foreign_key="question.id", ondelete="CASCADE", index=True)
    label: str = Field(max_length=1)  # A, B, C, D (thu tu goc trong file Word)
    content: str = Field(sa_type=UnicodeText)

    question: Question | None = Relationship(back_populates="options")


# ---------------------------------------------------------------- Ca thi


class ExamSession(SQLModel, table=True):
    """Ca thi: sinh vien chi bat dau duoc khi de da xuat ban va ca dang mo trong khung gio."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exam_id: uuid.UUID = Field(foreign_key="exam.id", ondelete="CASCADE", index=True)
    name: str = Field(max_length=255, sa_type=Unicode(255))
    start_at: datetime = Field(sa_type=DateTime(timezone=True))  # type: ignore
    end_at: datetime = Field(sa_type=DateTime(timezone=True))  # type: ignore
    is_open: bool = True
    max_attempts: int = 1  # so luot toi da moi sinh vien trong ca
    created_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))  # type: ignore

    exam: Exam | None = Relationship(back_populates="sessions")


# ---------------------------------------------------------------- Bai lam


class Attempt(SQLModel, table=True):
    """Mot luot lam bai. layout_json luu thu tu cau / nhom / lua chon da hoan vi cua rieng
    luot nay de mo lai bai van dung thu tu cu; cham diem theo ID lua chon goc."""

    __table_args__ = (Index("ix_attempt_status_deadline", "status", "deadline_at"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    exam_id: uuid.UUID = Field(foreign_key="exam.id", index=True)  # NO ACTION
    session_id: uuid.UUID | None = Field(default=None, foreign_key="examsession.id", index=True)  # NO ACTION
    user_id: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    status: str = Field(default=AttemptStatus.in_progress, max_length=20)
    shuffle_seed: int
    layout_json: str | None = Field(default=None, sa_type=UnicodeText)
    started_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))  # type: ignore
    deadline_at: datetime = Field(sa_type=DateTime(timezone=True))  # type: ignore
    submitted_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))  # type: ignore
    auto_submitted: bool = False
    total_questions: int = 0
    correct_count: int = 0
    wrong_count: int = 0
    skipped_count: int = 0
    score: float = 0  # = so cau dung (thang total_questions, mac dinh /100)

    answers: list["AttemptAnswer"] = Relationship(back_populates="attempt", cascade_delete=True)


class AttemptAnswer(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("attempt_id", "question_id"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    attempt_id: uuid.UUID = Field(foreign_key="attempt.id", ondelete="CASCADE", index=True)
    question_id: uuid.UUID = Field(foreign_key="question.id", index=True)  # NO ACTION
    selected_option_id: uuid.UUID | None = Field(default=None, foreign_key="questionoption.id")  # NO ACTION
    # So thu tu thay doi phia app: ban ghi co client_seq nho hon / bang ban dang luu bi bo qua
    client_seq: int = 0
    is_correct: bool | None = None  # chi duoc tinh khi nop bai
    answered_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))  # type: ignore

    attempt: Attempt | None = Relationship(back_populates="answers")
