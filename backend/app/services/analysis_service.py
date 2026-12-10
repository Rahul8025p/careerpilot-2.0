"""Service orchestrating the Resume & Job Analysis Agent and DB persistence."""

from sqlalchemy.orm import Session

from app.agents.resume_job_analysis_agent import ResumeJobAnalysisAgent
from app.api.routes.usage import persist_usage_events
from app.core.ai_usage import collect_ai_usage
from app.core.exceptions import BadRequestError
from app.core.logging import get_logger
from app.models.job import Job
from app.models.job_match import JobMatch
from app.models.resume import Resume, ResumeVersion
from app.models.user import User
from app.schemas.analysis import AnalyzeResumeJobRequest, AnalyzeResumeJobResponse
from app.schemas.resume import StructuredCandidateProfile
from app.services.crud_helpers import ensure_owner, get_or_404
from app.services.resume_parser import extract_structured_profile

logger = get_logger(__name__)


def run_resume_job_analysis(
    db: Session,
    payload: AnalyzeResumeJobRequest,
    current_user: User,
    agent: ResumeJobAnalysisAgent,
) -> AnalyzeResumeJobResponse:
    """Analyze an owned Resume + Job pair and persist the JobMatch result."""
    resume = get_or_404(db, Resume, payload.resume_id, "Resume")
    ensure_owner(resume.user_id, current_user.id, "Resume")

    job = get_or_404(db, Job, payload.job_id, "Job")
    ensure_owner(job.user_id, current_user.id, "Job")

    profile_dict = resume.parsed_data
    fallback_text = resume.raw_text

    if payload.resume_version_id is not None:
        version = get_or_404(
            db, ResumeVersion, payload.resume_version_id, "ResumeVersion"
        )
        if version.resume_id != resume.id:
            raise BadRequestError(
                f"ResumeVersion '{payload.resume_version_id}' does not belong to Resume '{resume.id}'."
            )
        profile_dict = version.structured_content or profile_dict
        fallback_text = version.content_text

    if profile_dict:
        profile = StructuredCandidateProfile(**profile_dict)
    else:
        profile = extract_structured_profile(fallback_text)

    with collect_ai_usage() as usage_events:
        analysis = agent.analyze(
            profile=profile,
            job_description=job.description,
            job_title=job.title,
        )

    job.extracted_requirements = analysis.job_requirements.model_dump()

    job_match = JobMatch(
        resume_id=resume.id,
        resume_version_id=payload.resume_version_id,
        job_id=job.id,
        match_score=analysis.match_score,
        status="analyzed",
        matched_skills=analysis.matching_skills,
        missing_skills=analysis.missing_skills,
        analysis_summary=analysis.analysis_summary,
        recommendations={
            "score_breakdown": analysis.score_breakdown.model_dump(),
            "relevant_projects": [
                p.model_dump() for p in analysis.relevant_projects
            ],
            "strengths": analysis.strengths,
            "weaknesses": analysis.weaknesses,
            "actionable_recommendations": analysis.recommendations,
        },
    )
    db.add(job_match)
    db.commit()
    db.refresh(job_match)
    persist_usage_events(
        db,
        user_id=current_user.id,
        operation="resume_job_analysis",
        events=usage_events,
    )

    logger.info(
        "Persisted analysis job_match_id=%s score=%.1f",
        job_match.id,
        analysis.match_score,
    )
    return AnalyzeResumeJobResponse(
        job_match_id=job_match.id,
        resume_id=resume.id,
        resume_version_id=payload.resume_version_id,
        job_id=job.id,
        analysis=analysis,
    )
