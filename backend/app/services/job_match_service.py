"""CRUD operations for JobMatch resources scoped to the authenticated user."""

import uuid
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError
from app.core.logging import get_logger
from app.models.job import Job
from app.models.job_match import JobMatch
from app.models.resume import Resume, ResumeVersion
from app.models.user import User
from app.schemas.job_match import JobMatchCreate, JobMatchUpdate
from app.services.crud_helpers import apply_partial_update, ensure_owner, get_or_404

logger = get_logger(__name__)


def _validate_version_belongs_to_resume(
    db: Session,
    resume_id: uuid.UUID,
    resume_version_id: Optional[uuid.UUID],
) -> None:
    if resume_version_id is None:
        return
    version = get_or_404(db, ResumeVersion, resume_version_id, "ResumeVersion")
    if version.resume_id != resume_id:
        raise BadRequestError(
            f"ResumeVersion '{resume_version_id}' does not belong to Resume '{resume_id}'."
        )


def create_job_match(
    db: Session, payload: JobMatchCreate, current_user: User
) -> JobMatch:
    """Create a resume-to-job match record owned by current_user."""
    resume = get_or_404(db, Resume, payload.resume_id, "Resume")
    ensure_owner(resume.user_id, current_user.id, "Resume")

    job = get_or_404(db, Job, payload.job_id, "Job")
    ensure_owner(job.user_id, current_user.id, "Job")

    _validate_version_belongs_to_resume(db, payload.resume_id, payload.resume_version_id)

    job_match = JobMatch(**payload.model_dump())
    db.add(job_match)
    db.commit()
    db.refresh(job_match)
    logger.info(
        "Created job_match id=%s resume_id=%s job_id=%s",
        job_match.id,
        job_match.resume_id,
        job_match.job_id,
    )
    return job_match


def list_job_matches(
    db: Session,
    current_user: User,
    resume_id: Optional[uuid.UUID] = None,
    job_id: Optional[uuid.UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[JobMatch]:
    """List job matches belonging exclusively to current_user."""
    stmt = (
        select(JobMatch)
        .join(Resume, JobMatch.resume_id == Resume.id)
        .where(Resume.user_id == current_user.id)
        .order_by(JobMatch.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if resume_id is not None:
        stmt = stmt.where(JobMatch.resume_id == resume_id)
    if job_id is not None:
        stmt = stmt.where(JobMatch.job_id == job_id)
    return list(db.scalars(stmt).all())


def get_job_match(
    db: Session, match_id: uuid.UUID, current_user: User
) -> JobMatch:
    """Fetch a single job match if owned by current_user."""
    job_match = get_or_404(db, JobMatch, match_id, "JobMatch")
    resume = get_or_404(db, Resume, job_match.resume_id, "Resume")
    ensure_owner(resume.user_id, current_user.id, "JobMatch")
    return job_match


def update_job_match(
    db: Session, match_id: uuid.UUID, payload: JobMatchUpdate, current_user: User
) -> JobMatch:
    """Update a job match record owned by current_user."""
    job_match = get_job_match(db, match_id, current_user)
    if payload.resume_version_id is not None:
        _validate_version_belongs_to_resume(
            db, job_match.resume_id, payload.resume_version_id
        )

    apply_partial_update(job_match, payload)
    db.commit()
    db.refresh(job_match)
    logger.info("Updated job_match id=%s", job_match.id)
    return job_match


def delete_job_match(
    db: Session, match_id: uuid.UUID, current_user: User
) -> None:
    """Delete a job match record owned by current_user."""
    job_match = get_job_match(db, match_id, current_user)
    db.delete(job_match)
    db.commit()
    logger.info("Deleted job_match id=%s", match_id)
