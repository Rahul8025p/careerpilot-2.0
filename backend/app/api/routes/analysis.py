"""Protected FastAPI route for running the Resume & Job Analysis Agent."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.agents.resume_job_analysis_agent import ResumeJobAnalysisAgent
from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.analysis import AnalyzeResumeJobRequest, AnalyzeResumeJobResponse
from app.schemas.common import ErrorResponse
from app.services import analysis_service

router = APIRouter(prefix="/analysis", tags=["Analysis"])


def get_analysis_agent() -> ResumeJobAnalysisAgent:
    """Dependency provider for ResumeJobAnalysisAgent (overridable in tests)."""
    return ResumeJobAnalysisAgent()


@router.post(
    "/resume-job",
    response_model=AnalyzeResumeJobResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Analyze a resume against a job description",
)
def analyze_resume_against_job(
    payload: AnalyzeResumeJobRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    agent: ResumeJobAnalysisAgent = Depends(get_analysis_agent),
) -> AnalyzeResumeJobResponse:
    """Run the Resume & Job Analysis Agent and persist the structured JobMatch result."""
    return analysis_service.run_resume_job_analysis(db, payload, current_user, agent)
