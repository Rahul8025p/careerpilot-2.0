"""Protected FastAPI route for the LangGraph CareerPilot supervisor workflow."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.agents.interview_prep_agent import InterviewPrepAgent
from app.agents.resume_job_analysis_agent import ResumeJobAnalysisAgent
from app.agents.resume_optimization_agent import ResumeOptimizationAgent
from app.api.dependencies import get_current_user
from app.api.routes.analysis import get_analysis_agent
from app.api.routes.interview_prep import get_interview_prep_agent
from app.api.routes.optimization import get_embedding_client, get_optimization_agent
from app.core.database import get_db
from app.core.llm import EmbeddingClient
from app.models.user import User
from app.schemas.common import ErrorResponse
from app.schemas.interview_prep import (
    CareerPilotWorkflowRequest,
    CareerPilotWorkflowResponse,
)
from app.services import interview_prep_service

router = APIRouter(prefix="/workflows", tags=["Workflows"])


@router.post(
    "/career-pilot/run",
    response_model=CareerPilotWorkflowResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
    summary="Run the end-to-end LangGraph CareerPilot supervisor workflow",
)
def run_career_pilot_workflow(
    payload: CareerPilotWorkflowRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    analysis_agent: ResumeJobAnalysisAgent = Depends(get_analysis_agent),
    optimization_agent: ResumeOptimizationAgent = Depends(get_optimization_agent),
    interview_agent: InterviewPrepAgent = Depends(get_interview_prep_agent),
    embedding_client: EmbeddingClient = Depends(get_embedding_client),
) -> CareerPilotWorkflowResponse:
    """Coordinate Resume & Job Analysis -> Skill Gap Analysis -> Optimization -> Interview Prep."""
    return interview_prep_service.run_full_career_pilot_workflow(
        db,
        payload,
        current_user,
        analysis_agent=analysis_agent,
        optimization_agent=optimization_agent,
        interview_agent=interview_agent,
        embedding_client=embedding_client,
    )
