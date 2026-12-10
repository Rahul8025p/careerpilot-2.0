"""Add interview_prep_sessions table

Revision ID: 0004_interview_prep
Revises: 0003_pgvector_optimization
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_interview_prep"
down_revision: Union[str, Sequence[str], None] = "0003_pgvector_optimization"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "interview_prep_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("resume_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("resume_version_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_match_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("prep_data", _json_type(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["job_match_id"], ["job_matches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["resume_version_id"], ["resume_versions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_interview_prep_sessions_job_id"),
        "interview_prep_sessions",
        ["job_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_interview_prep_sessions_resume_id"),
        "interview_prep_sessions",
        ["resume_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_interview_prep_sessions_user_id"),
        "interview_prep_sessions",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_interview_prep_sessions_user_id"),
        table_name="interview_prep_sessions",
    )
    op.drop_index(
        op.f("ix_interview_prep_sessions_resume_id"),
        table_name="interview_prep_sessions",
    )
    op.drop_index(
        op.f("ix_interview_prep_sessions_job_id"),
        table_name="interview_prep_sessions",
    )
    op.drop_table("interview_prep_sessions")
