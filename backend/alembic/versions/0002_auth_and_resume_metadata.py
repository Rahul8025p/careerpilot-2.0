"""Add user authentication fields and resume file metadata columns

Revision ID: 0002_auth_and_resume_metadata
Revises: 0001_initial_schema
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_auth_and_resume_metadata"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )

    op.add_column(
        "resumes",
        sa.Column("mime_type", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "resumes",
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
    )
    op.add_column(
        "resumes",
        sa.Column("storage_path", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "resumes",
        sa.Column("checksum_sha256", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("resumes", "checksum_sha256")
    op.drop_column("resumes", "storage_path")
    op.drop_column("resumes", "file_size_bytes")
    op.drop_column("resumes", "mime_type")

    op.drop_column("users", "is_active")
    op.drop_column("users", "hashed_password")
