"""Protected FastAPI routes for RAG indexing, Resume Optimization Agent, and human approval."""

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.agents.resume_optimization_agent import ResumeOptimizationAgent
from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.core.llm import EmbeddingClient, OpenAICompatibleEmbeddingClient
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.optimization import (
    AcceptAllRequest,
    ApplyOptimizationResponse,
    OptimizationChangeRead,
    ResumeIndexResponse,
    ResumeOptimizationRead,
    RunOptimizationRequest,
)
from app.services import optimization_service

router = APIRouter(tags=["Optimization"])


def get_embedding_client() -> EmbeddingClient:
    """Dependency provider for EmbeddingClient (overridable in tests)."""
    return OpenAICompatibleEmbeddingClient()


def get_optimization_agent() -> ResumeOptimizationAgent:
    """Dependency provider for ResumeOptimizationAgent (overridable in tests)."""
    return ResumeOptimizationAgent()


@router.post(
    "/resumes/{resume_id}/index",
    response_model=ResumeIndexResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Chunk and embed a resume into pgvector",
)
def index_resume(
    resume_id: uuid.UUID,
    resume_version_id: Optional[uuid.UUID] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedding_client: EmbeddingClient = Depends(get_embedding_client),
) -> ResumeIndexResponse:
    """Split a resume into semantic chunks, generate embeddings, and store them in pgvector."""
    return optimization_service.index_resume_for_rag(
        db,
        resume_id=resume_id,
        current_user=current_user,
        embedding_client=embedding_client,
        resume_version_id=resume_version_id,
    )


@router.post(
    "/optimization/run",
    response_model=ResumeOptimizationRead,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Run the Resume Optimization Agent with RAG evidence validation",
)
def run_optimization(
    payload: RunOptimizationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    agent: ResumeOptimizationAgent = Depends(get_optimization_agent),
    embedding_client: EmbeddingClient = Depends(get_embedding_client),
) -> ResumeOptimizationRead:
    """Retrieve resume evidence from pgvector, generate proposals, and validate against hallucinations."""
    return optimization_service.run_resume_optimization(
        db, payload, current_user, agent, embedding_client
    )


@router.get(
    "/optimization",
    response_model=List[ResumeOptimizationRead],
    responses={401: {"model": ErrorResponse}},
    summary="List my optimization runs",
)
def list_optimizations(
    resume_id: Optional[uuid.UUID] = Query(default=None),
    job_id: Optional[uuid.UUID] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ResumeOptimizationRead]:
    """List resume optimization runs owned by the authenticated user."""
    return optimization_service.list_optimizations(
        db,
        current_user,
        resume_id=resume_id,
        job_id=job_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/optimization/{optimization_id}",
    response_model=ResumeOptimizationRead,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Get an optimization run and its proposed changes",
)
def get_optimization(
    optimization_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeOptimizationRead:
    """Retrieve proposed changes, supporting evidence, validation, and approval statuses."""
    return optimization_service.get_optimization(db, optimization_id, current_user)


@router.post(
    "/optimization/{optimization_id}/changes/{change_id}/accept",
    response_model=OptimizationChangeRead,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Accept a single verified optimization change",
)
def accept_optimization_change(
    optimization_id: uuid.UUID,
    change_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OptimizationChangeRead:
    """Approve an individual verified change."""
    return optimization_service.accept_change(
        db, optimization_id, change_id, current_user
    )


@router.post(
    "/optimization/{optimization_id}/changes/{change_id}/reject",
    response_model=OptimizationChangeRead,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Reject a single optimization change",
)
def reject_optimization_change(
    optimization_id: uuid.UUID,
    change_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OptimizationChangeRead:
    """Reject an individual proposed change."""
    return optimization_service.reject_change(
        db, optimization_id, change_id, current_user
    )


@router.post(
    "/optimization/{optimization_id}/accept-all",
    response_model=ResumeOptimizationRead | ApplyOptimizationResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Accept all verified changes (and optionally create a new ResumeVersion)",
)
def accept_all_changes(
    optimization_id: uuid.UUID,
    payload: AcceptAllRequest = AcceptAllRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeOptimizationRead | ApplyOptimizationResponse:
    """Approve all evidence-verified changes, skipping any rejected_unsupported items."""
    optimization = optimization_service.accept_all_verified(
        db, optimization_id, current_user
    )
    if payload.apply_immediately:
        return optimization_service.apply_accepted_changes_as_version(
            db,
            optimization_id,
            current_user,
            version_label=payload.version_label,
        )
    return optimization


@router.post(
    "/optimization/{optimization_id}/apply",
    response_model=ApplyOptimizationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Save accepted optimization changes as a new ResumeVersion",
)
def apply_optimization(
    optimization_id: uuid.UUID,
    version_label: Optional[str] = Query(default=None, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplyOptimizationResponse:
    """Materialize accepted changes into a new versioned snapshot in resume_versions."""
    return optimization_service.apply_accepted_changes_as_version(
        db, optimization_id, current_user, version_label=version_label
    )
