"""Add ai_usage_logs table, composite indexes, and pgvector HNSW cosine index

Revision ID: 0005_prod_indexes_ai_usage
Revises: 0004_interview_prep
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0005_prod_indexes_ai_usage"
down_revision: Union[str, Sequence[str], None] = "0004_interview_prep"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_usage_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("call_type", sa.String(length=32), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_usage_logs_created_at"),
        "ai_usage_logs",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_usage_logs_operation"),
        "ai_usage_logs",
        ["operation"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_usage_logs_user_id"),
        "ai_usage_logs",
        ["user_id"],
        unique=False,
    )

    # Composite query indexes for common user-scoped lookups
    op.create_index(
        "ix_resumes_user_created",
        "resumes",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_jobs_user_created",
        "jobs",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_job_matches_resume_job",
        "job_matches",
        ["resume_id", "job_id"],
        unique=False,
    )

    # pgvector HNSW index for fast approximate cosine similarity search
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_resume_chunks_embedding_hnsw "
        "ON resume_chunks USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_resume_chunks_embedding_hnsw")
    op.drop_index("ix_job_matches_resume_job", table_name="job_matches")
    op.drop_index("ix_jobs_user_created", table_name="jobs")
    op.drop_index("ix_resumes_user_created", table_name="resumes")

    op.drop_index(op.f("ix_ai_usage_logs_user_id"), table_name="ai_usage_logs")
    op.drop_index(op.f("ix_ai_usage_logs_operation"), table_name="ai_usage_logs")
    op.drop_index(op.f("ix_ai_usage_logs_created_at"), table_name="ai_usage_logs")
    op.drop_table("ai_usage_logs")
