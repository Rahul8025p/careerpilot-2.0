"""JobMatch ORM model linking a resume (and optional version) to a target job."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType

if TYPE_CHECKING:
    from app.models.job import Job
    from app.models.resume import Resume, ResumeVersion


class JobMatch(Base):
    """Stores alignment analysis and gap results between a Resume and a Job."""

    __tablename__ = "job_matches"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    resume_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resumes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    resume_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_versions.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    match_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), default="pending", nullable=False
    )
    matched_skills: Mapped[Optional[List[str]]] = mapped_column(
        JSONType, nullable=True
    )
    missing_skills: Mapped[Optional[List[str]]] = mapped_column(
        JSONType, nullable=True
    )
    analysis_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommendations: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSONType, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    resume: Mapped["Resume"] = relationship(back_populates="job_matches")
    resume_version: Mapped[Optional["ResumeVersion"]] = relationship(
        back_populates="job_matches"
    )
    job: Mapped["Job"] = relationship(back_populates="job_matches")
