"""Protected API routes for Resumes, file upload/parsing, and ResumeVersions."""

import uuid
from typing import List, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.resume import (
    ResumeCreate,
    ResumeRead,
    ResumeUpdate,
    ResumeVersionCreate,
    ResumeVersionRead,
    ResumeVersionUpdate,
    StructuredCandidateProfile,
)
from app.services import resume_service

router = APIRouter(prefix="/resumes", tags=["Resumes"])


@router.post(
    "/upload",
    response_model=ResumeRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
    },
    summary="Upload and parse a PDF or DOCX resume",
)
async def upload_resume(
    file: UploadFile = File(..., description="PDF (.pdf) or Word (.docx) resume file"),
    title: Optional[str] = Form(default=None, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeRead:
    """Validate file type/size, extract text, store metadata, and build a structured profile."""
    return await resume_service.upload_resume_file(db, file, current_user, title=title)


@router.post(
    "",
    response_model=ResumeRead,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse}},
    summary="Create a resume from text",
)
def create_resume(
    payload: ResumeCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeRead:
    """Create a resume for the authenticated user and automatically seed Version 1."""
    return resume_service.create_resume(db, payload, current_user)


@router.get(
    "",
    response_model=List[ResumeRead],
    responses={401: {"model": ErrorResponse}},
    summary="List my resumes",
)
def list_resumes(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ResumeRead]:
    """List resumes owned by the authenticated user."""
    return resume_service.list_resumes(db, current_user, limit=limit, offset=offset)


@router.get(
    "/{resume_id}",
    response_model=ResumeRead,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get a resume by ID",
)
def get_resume(
    resume_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeRead:
    """Fetch a single resume owned by the authenticated user."""
    return resume_service.get_resume(db, resume_id, current_user)


@router.get(
    "/{resume_id}/profile",
    response_model=StructuredCandidateProfile,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get structured candidate profile for a resume",
)
def get_resume_profile(
    resume_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StructuredCandidateProfile:
    """Return the extracted structured candidate profile (education, experience, projects, skills, achievements, certifications)."""
    resume = resume_service.get_resume(db, resume_id, current_user)
    return StructuredCandidateProfile(**(resume.parsed_data or {}))


@router.patch(
    "/{resume_id}",
    response_model=ResumeRead,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Update a resume",
)
def update_resume(
    resume_id: uuid.UUID,
    payload: ResumeUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeRead:
    """Partially update a resume owned by the authenticated user."""
    return resume_service.update_resume(db, resume_id, payload, current_user)


@router.delete(
    "/{resume_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Delete a resume",
)
def delete_resume(
    resume_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a resume owned by the authenticated user."""
    resume_service.delete_resume(db, resume_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{resume_id}/versions",
    response_model=ResumeVersionRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Create a resume version",
)
def create_resume_version(
    resume_id: uuid.UUID,
    payload: ResumeVersionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeVersionRead:
    """Add a new snapshot under a resume owned by the authenticated user."""
    return resume_service.create_resume_version(db, resume_id, payload, current_user)


@router.get(
    "/{resume_id}/versions",
    response_model=List[ResumeVersionRead],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="List versions of a resume",
)
def list_resume_versions(
    resume_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ResumeVersionRead]:
    """List all versions for a specific resume owned by the authenticated user."""
    return resume_service.list_resume_versions(db, resume_id, current_user)


@router.get(
    "/{resume_id}/versions/{version_id}",
    response_model=ResumeVersionRead,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get a resume version",
)
def get_resume_version(
    resume_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeVersionRead:
    """Fetch a single version snapshot belonging to the authenticated user's resume."""
    return resume_service.get_resume_version(db, resume_id, version_id, current_user)


@router.patch(
    "/{resume_id}/versions/{version_id}",
    response_model=ResumeVersionRead,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Update a resume version",
)
def update_resume_version(
    resume_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: ResumeVersionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeVersionRead:
    """Update a resume version snapshot owned by the authenticated user."""
    return resume_service.update_resume_version(
        db, resume_id, version_id, payload, current_user
    )


@router.delete(
    "/{resume_id}/versions/{version_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Delete a resume version",
)
def delete_resume_version(
    resume_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a resume version owned by the authenticated user."""
    resume_service.delete_resume_version(db, resume_id, version_id, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
