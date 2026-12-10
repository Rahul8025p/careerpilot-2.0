"""Add pgvector extension, resume_chunks, resume_optimizations, and optimization_changes

Revision ID: 0003_pgvector_optimization
Revises: 0002_auth_and_resume_metadata
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import pgvector.sqlalchemy
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_pgvector_optimization"
down_revision: Union[str, Sequence[str], None] = "0002_auth_and_resume_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "resume_chunks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("resume_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("resume_version_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(length=64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "embedding",
            pgvector.sqlalchemy.Vector(1536).with_variant(sa.JSON(), "sqlite"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["resume_version_id"], ["resume_versions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_resume_chunks_resume_id"), "resume_chunks", ["resume_id"], unique=False
    )
    op.create_index(
        op.f("ix_resume_chunks_resume_version_id"),
        "resume_chunks",
        ["resume_version_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_resume_chunks_section"), "resume_chunks", ["section"], unique=False
    )

    op.create_table(
        "resume_optimizations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("resume_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("base_version_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_match_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("applied_version_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("reordered_skills", _json_type(), nullable=True),
        sa.Column("retrieved_evidence", _json_type(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["applied_version_id"], ["resume_versions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["base_version_id"], ["resume_versions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["job_match_id"], ["job_matches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_resume_optimizations_job_id"),
        "resume_optimizations",
        ["job_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_resume_optimizations_resume_id"),
        "resume_optimizations",
        ["resume_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_resume_optimizations_user_id"),
        "resume_optimizations",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "optimization_changes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("optimization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("target_section", sa.String(length=64), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("proposed_text", sa.Text(), nullable=False),
        sa.Column("supporting_evidence", sa.Text(), nullable=False),
        sa.Column("evidence_chunk_ids", _json_type(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("validation_status", sa.String(length=50), nullable=False),
        sa.Column("validation_notes", sa.Text(), nullable=True),
        sa.Column("approval_status", sa.String(length=50), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["optimization_id"], ["resume_optimizations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_optimization_changes_optimization_id"),
        "optimization_changes",
        ["optimization_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_optimization_changes_optimization_id"),
        table_name="optimization_changes",
    )
    op.drop_table("optimization_changes")

    op.drop_index(
        op.f("ix_resume_optimizations_user_id"), table_name="resume_optimizations"
    )
    op.drop_index(
        op.f("ix_resume_optimizations_resume_id"), table_name="resume_optimizations"
    )
    op.drop_index(
        op.f("ix_resume_optimizations_job_id"), table_name="resume_optimizations"
    )
    op.drop_table("resume_optimizations")

    op.drop_index(op.f("ix_resume_chunks_section"), table_name="resume_chunks")
    op.drop_index(
        op.f("ix_resume_chunks_resume_version_id"), table_name="resume_chunks"
    )
    op.drop_index(op.f("ix_resume_chunks_resume_id"), table_name="resume_chunks")
    op.drop_table("resume_chunks")
