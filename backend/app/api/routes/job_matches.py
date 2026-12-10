"""Protected API routes for JobMatches (user-isolated)."""

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.job_match import JobMatchCreate, JobMatchRead, JobMatchUpdate
from app.services import job_match_service

router = APIRouter(prefix="/job-matches", tags=["Job Matches"])


@router.post(
    "",
    response_model=JobMatchRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Create a job match record",
)
def create_job_match(
    payload: JobMatchCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobMatchRead:
    """Create a resume-to-job match record owned by the authenticated user."""
    return job_match_service.create_job_match(db, payload, current_user)


@router.get(
    "",
    response_model=List[JobMatchRead],
    responses={401: {"model": ErrorResponse}},
    summary="List my job matches",
)
def list_job_matches(
    resume_id: Optional[uuid.UUID] = Query(default=None),
    job_id: Optional[uuid.UUID] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[JobMatchRead]:
    """List job matches owned by the authenticated user."""
    return job_match_service.list_job_matches(
        db,
        current_user,
        resume_id=resume_id,
        job_id=job_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{match_id}",
    response_model=JobMatchRead,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get a job match by ID",
)
def get_job_match(
    match_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobMatchRead:
    """Fetch a single job match owned by the authenticated user."""
    return job_match_service.get_job_match(db, match_id, current_user)


@router.patch(
    "/{match_id}",
    response_model=JobMatchRead,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Update a job match record",
)
def update_job_match(
    match_id: uuid.UUID,
    payload: JobMatchUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobMatchRead:
    """Partially update a job match record owned by the authenticated user."""
    return job_match_service.update_job_match(db, match_id, payload, current_user)


@router.delete(
    "/{match_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Delete a job match record",
)
def delete_job_match(
    match_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a job match record owned by the authenticated user."""
    job_match_service.delete_job_match(db, match_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
