"""CRUD operations for Job resources scoped to the authenticated user."""

import uuid
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.job import Job
from app.models.user import User
from app.schemas.job import JobCreate, JobStatus, JobUpdate
from app.services.crud_helpers import apply_partial_update, ensure_owner, get_or_404

logger = get_logger(__name__)


def create_job(db: Session, payload: JobCreate, current_user: User) -> Job:
    """Create a target job posting owned by current_user."""
    job = Job(user_id=current_user.id, **payload.model_dump())
    db.add(job)
    db.commit()
    db.refresh(job)
    logger.info("Created job id=%s user_id=%s title=%s", job.id, current_user.id, job.title)
    return job


def list_jobs(
    db: Session,
    current_user: User,
    status: Optional[JobStatus] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[Job]:
    """List jobs belonging exclusively to current_user."""
    stmt = (
        select(Job)
        .where(Job.user_id == current_user.id)
        .order_by(Job.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if status is not None:
        stmt = stmt.where(Job.status == status)
    return list(db.scalars(stmt).all())


def get_job(db: Session, job_id: uuid.UUID, current_user: User) -> Job:
    """Fetch a single job if owned by current_user."""
    job = get_or_404(db, Job, job_id, "Job")
    ensure_owner(job.user_id, current_user.id, "Job")
    return job


def update_job(
    db: Session, job_id: uuid.UUID, payload: JobUpdate, current_user: User
) -> Job:
    """Update job fields owned by current_user."""
    job = get_job(db, job_id, current_user)
    apply_partial_update(job, payload)
    db.commit()
    db.refresh(job)
    logger.info("Updated job id=%s", job.id)
    return job


def delete_job(db: Session, job_id: uuid.UUID, current_user: User) -> None:
    """Delete a job posting owned by current_user."""
    job = get_job(db, job_id, current_user)
    db.delete(job)
    db.commit()
    logger.info("Deleted job id=%s", job_id)
