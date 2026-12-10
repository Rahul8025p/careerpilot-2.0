"""Service orchestrating the Interview Preparation Agent and LangGraph workflow."""

import uuid
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.interview_prep_agent import InterviewPrepAgent
from app.agents.resume_job_analysis_agent import ResumeJobAnalysisAgent
from app.agents.resume_optimization_agent import ResumeOptimizationAgent
from app.api.routes.usage import persist_usage_events
from app.core.ai_usage import collect_ai_usage
from app.core.exceptions import BadRequestError
from app.core.llm import EmbeddingClient
from app.core.logging import get_logger
from app.models.interview_prep import InterviewPrepSession
from app.models.job import Job
from app.models.job_match import JobMatch
from app.models.resume import Resume
from app.models.user import User
from app.schemas.interview_prep import (
    CareerPilotWorkflowRequest,
    CareerPilotWorkflowResponse,
    GenerateInterviewPrepRequest,
)
from app.services.crud_helpers import ensure_owner, get_or_404
from app.services.optimization_service import _resolve_resume_text_and_profile
from app.workflows.career_pilot_graph import execute_career_pilot_workflow

logger = get_logger(__name__)


def generate_interview_prep(
    db: Session,
    payload: GenerateInterviewPrepRequest,
    current_user: User,
    agent: InterviewPrepAgent,
) -> InterviewPrepSession:
    """Generate and persist tailored interview prep material for an owned resume and job."""
    resume = get_or_404(db, Resume, payload.resume_id, "Resume")
    ensure_owner(resume.user_id, current_user.id, "Resume")

    job = get_or_404(db, Job, payload.job_id, "Job")
    ensure_owner(job.user_id, current_user.id, "Job")

    _, profile = _resolve_resume_text_and_profile(
        db, resume, payload.resume_version_id
    )

    job_match: Optional[JobMatch] = None
    if payload.job_match_id is not None:
        job_match = get_or_404(db, JobMatch, payload.job_match_id, "JobMatch")
        if job_match.resume_id != resume.id or job_match.job_id != job.id:
            raise BadRequestError(
                "JobMatch does not correspond to the provided Resume and Job."
            )
    else:
        job_match = db.scalar(
            select(JobMatch)
            .where(JobMatch.resume_id == resume.id, JobMatch.job_id == job.id)
            .order_by(JobMatch.created_at.desc())
        )

    relevant_projects = (
        (job_match.recommendations or {}).get("relevant_projects")
        if job_match is not None
        else []
    )
    with collect_ai_usage() as usage_events:
        prep_output = agent.generate(
            profile=profile,
            job_title=job.title,
            job_description=job.description,
            match_score=job_match.match_score if job_match else None,
            analysis_summary=job_match.analysis_summary if job_match else None,
            missing_skills=job_match.missing_skills if job_match else [],
            relevant_projects=relevant_projects,
            questions_per_category=payload.questions_per_category,
        )

    session_row = InterviewPrepSession(
        user_id=current_user.id,
        resume_id=resume.id,
        resume_version_id=payload.resume_version_id,
        job_id=job.id,
        job_match_id=job_match.id if job_match else None,
        prep_data=prep_output.model_dump(),
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    persist_usage_events(
        db,
        user_id=current_user.id,
        operation="interview_prep",
        events=usage_events,
    )
    logger.info("Persisted interview_prep_session id=%s", session_row.id)
    return session_row


def list_interview_prep_sessions(
    db: Session,
    current_user: User,
    resume_id: Optional[uuid.UUID] = None,
    job_id: Optional[uuid.UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[InterviewPrepSession]:
    """List interview preparation sessions owned by current_user."""
    stmt = (
        select(InterviewPrepSession)
        .where(InterviewPrepSession.user_id == current_user.id)
        .order_by(InterviewPrepSession.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if resume_id is not None:
        stmt = stmt.where(InterviewPrepSession.resume_id == resume_id)
    if job_id is not None:
        stmt = stmt.where(InterviewPrepSession.job_id == job_id)
    return list(db.scalars(stmt).all())


def get_interview_prep_session(
    db: Session,
    session_id: uuid.UUID,
    current_user: User,
) -> InterviewPrepSession:
    """Fetch an interview prep session owned by current_user."""
    row = get_or_404(
        db, InterviewPrepSession, session_id, "InterviewPrepSession"
    )
    ensure_owner(row.user_id, current_user.id, "InterviewPrepSession")
    return row


def run_full_career_pilot_workflow(
    db: Session,
    payload: CareerPilotWorkflowRequest,
    current_user: User,
    *,
    analysis_agent: ResumeJobAnalysisAgent,
    optimization_agent: ResumeOptimizationAgent,
    interview_agent: InterviewPrepAgent,
    embedding_client: EmbeddingClient,
) -> CareerPilotWorkflowResponse:
    """Validate ownership and run the LangGraph supervisor workflow."""
    resume = get_or_404(db, Resume, payload.resume_id, "Resume")
    ensure_owner(resume.user_id, current_user.id, "Resume")

    job = get_or_404(db, Job, payload.job_id, "Job")
    ensure_owner(job.user_id, current_user.id, "Job")

    raw_text, profile = _resolve_resume_text_and_profile(
        db, resume, payload.resume_version_id
    )

    return execute_career_pilot_workflow(
        db=db,
        current_user=current_user,
        resume_id=resume.id,
        job_id=job.id,
        resume_version_id=payload.resume_version_id,
        raw_text=raw_text,
        profile=profile,
        job=job,
        questions_per_category=payload.questions_per_category,
        max_retries_per_step=payload.max_retries_per_step,
        max_steps=payload.max_steps,
        analysis_agent=analysis_agent,
        optimization_agent=optimization_agent,
        interview_agent=interview_agent,
        embedding_client=embedding_client,
    )
