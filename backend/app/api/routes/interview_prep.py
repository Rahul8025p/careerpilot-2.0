"""Protected FastAPI routes for the Interview Preparation Agent."""

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.agents.interview_prep_agent import InterviewPrepAgent
from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.interview_prep import (
    GenerateInterviewPrepRequest,
    InterviewPrepSessionRead,
)
from app.services import interview_prep_service

router = APIRouter(prefix="/interview-prep", tags=["Interview Preparation"])


def get_interview_prep_agent() -> InterviewPrepAgent:
    """Dependency provider for InterviewPrepAgent (overridable in tests)."""
    return InterviewPrepAgent()


@router.post(
    "/generate",
    response_model=InterviewPrepSessionRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Generate tailored interview preparation questions",
)
def generate_interview_preparation(
    payload: GenerateInterviewPrepRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    agent: InterviewPrepAgent = Depends(get_interview_prep_agent),
) -> InterviewPrepSessionRead:
    """Generate technical, project-based, behavioral, and missing-skill interview questions."""
    return interview_prep_service.generate_interview_prep(
        db, payload, current_user, agent
    )


@router.get(
    "",
    response_model=List[InterviewPrepSessionRead],
    responses={401: {"model": ErrorResponse}},
    summary="List my interview preparation sessions",
)
def list_interview_preparations(
    resume_id: Optional[uuid.UUID] = Query(default=None),
    job_id: Optional[uuid.UUID] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[InterviewPrepSessionRead]:
    """List interview preparation sessions owned by the authenticated user."""
    return interview_prep_service.list_interview_prep_sessions(
        db,
        current_user,
        resume_id=resume_id,
        job_id=job_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{session_id}",
    response_model=InterviewPrepSessionRead,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get an interview preparation session by ID",
)
def get_interview_preparation(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InterviewPrepSessionRead:
    """Retrieve a persisted interview preparation session owned by the user."""
    return interview_prep_service.get_interview_prep_session(
        db, session_id, current_user
    )
