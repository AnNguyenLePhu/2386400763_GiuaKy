"""Phien ban de, ca thi, hinh anh, thu tu theo luot, client_seq; bo bang item mau

Revision ID: 6291849a9eca
Revises: 9c0cf5e5e470
Create Date: 2026-12-21 10:51:23.368140

Ghi chu SQL Server:
- Ten khoa ngoai tao boi baseline do SQL Server tu dat (FK__attempt__exam_id__xxxx) nen duoc
  tra cuu luc chay thay vi viet cung.
- Cot NOT NULL moi duoc them voi gia tri mac dinh roi dien du lieu cho ban ghi cu.
- attempt.exam_id doi tu ON DELETE CASCADE sang NO ACTION de khong tao nhieu duong cascade
  (exam -> examsession -> attempt va exam -> attempt).
"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

# revision identifiers, used by Alembic.
revision = "6291849a9eca"
down_revision = "9c0cf5e5e470"
branch_labels = None
depends_on = None


def _drop_fk(table: str, column: str) -> None:
    bind = op.get_bind()
    names = bind.execute(
        sa.text(
            """
            SELECT fk.name FROM sys.foreign_keys fk
            JOIN sys.foreign_key_columns fc ON fc.constraint_object_id = fk.object_id
            JOIN sys.columns c ON c.object_id = fc.parent_object_id AND c.column_id = fc.parent_column_id
            WHERE fk.parent_object_id = OBJECT_ID(:t) AND c.name = :c
            """
        ),
        {"t": table, "c": column},
    ).scalars().all()
    for name in names:
        op.drop_constraint(name, table, type_="foreignkey")


def upgrade():
    op.create_table(
        "examsession",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("exam_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Unicode(length=255), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exam.id"], name="fk_examsession_exam", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_examsession"),
    )
    op.create_index("ix_examsession_exam_id", "examsession", ["exam_id"], unique=False)
    op.create_table(
        "examasset",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("exam_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=True),
        sa.Column("file_name", sqlmodel.sql.sqltypes.AutoString(length=100), nullable=False),
        sa.Column("media_type", sqlmodel.sql.sqltypes.AutoString(length=50), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("url", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exam.id"], name="fk_examasset_exam", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["questiongroup.id"], name="fk_examasset_group"),
        sa.PrimaryKeyConstraint("id", name="pk_examasset"),
    )
    op.create_index("ix_examasset_exam_id", "examasset", ["exam_id"], unique=False)
    op.drop_table("item")

    # ---- attempt
    op.add_column("attempt", sa.Column("session_id", sa.Uuid(), nullable=True))
    op.add_column("attempt", sa.Column("layout_json", sa.UnicodeText(), nullable=True))
    op.create_index("ix_attempt_session_id", "attempt", ["session_id"], unique=False)
    op.create_index("ix_attempt_status_deadline", "attempt", ["status", "deadline_at"], unique=False)
    _drop_fk("attempt", "exam_id")
    op.create_foreign_key("fk_attempt_exam", "attempt", "exam", ["exam_id"], ["id"])
    op.create_foreign_key("fk_attempt_session", "attempt", "examsession", ["session_id"], ["id"])

    # ---- attemptanswer
    op.add_column(
        "attemptanswer",
        sa.Column("client_seq", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )

    # ---- exam: phien ban
    op.add_column("exam", sa.Column("family_id", sa.Uuid(), nullable=True))
    op.add_column("exam", sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")))
    op.add_column("exam", sa.Column("parent_id", sa.Uuid(), nullable=True))
    op.add_column(
        "exam",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("SYSDATETIMEOFFSET()")),
    )
    op.execute("UPDATE exam SET family_id = id WHERE family_id IS NULL")
    op.execute("UPDATE exam SET status = 'archived' WHERE status = 'closed'")
    op.alter_column("exam", "family_id", existing_type=sa.Uuid(), nullable=False)
    op.create_index("ix_exam_family_id", "exam", ["family_id"], unique=False)
    op.create_unique_constraint("uq_exam_family_version", "exam", ["family_id", "version"])
    op.create_foreign_key("fk_exam_parent", "exam", "exam", ["parent_id"], ["id"])

    # ---- questiongroup
    op.add_column("questiongroup", sa.Column("first_number", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.add_column("questiongroup", sa.Column("last_number", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.execute(
        """
        UPDATE g SET first_number = x.mn, last_number = x.mx
        FROM questiongroup g
        JOIN (SELECT group_id, MIN(number) mn, MAX(number) mx FROM question
              WHERE group_id IS NOT NULL GROUP BY group_id) x ON x.group_id = g.id
        """
    )
    op.create_unique_constraint("uq_questiongroup_exam_label", "questiongroup", ["exam_id", "label"])

    # ---- de cu da xuat ban: tao ca thi mo 30 ngay de sinh vien tiep tuc thi duoc
    op.execute(
        """
        INSERT INTO examsession (id, exam_id, name, start_at, end_at, is_open, max_attempts, created_at)
        SELECT NEWID(), id, N'Ca thi mặc định', SYSDATETIMEOFFSET(), DATEADD(day, 30, SYSDATETIMEOFFSET()),
               1, 3, SYSDATETIMEOFFSET()
        FROM exam WHERE status = 'published'
        """
    )


def downgrade():
    op.drop_constraint("uq_questiongroup_exam_label", "questiongroup", type_="unique")
    _drop_default = "DECLARE @n sysname; SELECT @n = d.name FROM sys.default_constraints d JOIN sys.columns c ON c.default_object_id = d.object_id WHERE d.parent_object_id = OBJECT_ID('{t}') AND c.name = '{c}'; IF @n IS NOT NULL EXEC('ALTER TABLE [{t}] DROP CONSTRAINT [' + @n + ']')"
    for t, c in [("questiongroup", "last_number"), ("questiongroup", "first_number"), ("exam", "updated_at"),
                 ("exam", "version"), ("attemptanswer", "client_seq")]:
        op.execute(_drop_default.format(t=t, c=c))
    op.drop_column("questiongroup", "last_number")
    op.drop_column("questiongroup", "first_number")
    op.drop_constraint("fk_exam_parent", "exam", type_="foreignkey")
    op.drop_constraint("uq_exam_family_version", "exam", type_="unique")
    op.drop_index("ix_exam_family_id", table_name="exam")
    op.drop_column("exam", "updated_at")
    op.drop_column("exam", "parent_id")
    op.drop_column("exam", "version")
    op.drop_column("exam", "family_id")
    op.drop_column("attemptanswer", "client_seq")
    op.drop_constraint("fk_attempt_session", "attempt", type_="foreignkey")
    op.drop_constraint("fk_attempt_exam", "attempt", type_="foreignkey")
    op.create_foreign_key(None, "attempt", "exam", ["exam_id"], ["id"], ondelete="CASCADE")
    op.drop_index("ix_attempt_status_deadline", table_name="attempt")
    op.drop_index("ix_attempt_session_id", table_name="attempt")
    op.drop_column("attempt", "layout_json")
    op.drop_column("attempt", "session_id")
    op.create_table(
        "item",
        sa.Column("title", sa.Unicode(length=255), nullable=False),
        sa.Column("description", sa.Unicode(length=255), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.drop_index("ix_examasset_exam_id", table_name="examasset")
    op.drop_table("examasset")
    op.drop_index("ix_examsession_exam_id", table_name="examsession")
    op.drop_table("examsession")
