"""Service orchestrating RAG indexing, Resume Optimization Agent, and human approval."""

import copy
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.resume_optimization_agent import ResumeOptimizationAgent
from app.api.routes.usage import persist_usage_events
from app.core.ai_usage import collect_ai_usage
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.llm import EmbeddingClient
from app.core.logging import get_logger
from app.models.job import Job
from app.models.job_match import JobMatch
from app.models.optimization import OptimizationChange, ResumeOptimization
from app.models.resume import Resume, ResumeVersion
from app.models.resume_chunk import ResumeChunk
from app.models.user import User
from app.schemas.optimization import (
    ApplyOptimizationResponse,
    ResumeIndexResponse,
    RunOptimizationRequest,
)
from app.schemas.resume import StructuredCandidateProfile
from app.services import rag_service
from app.services.crud_helpers import ensure_owner, get_or_404
from app.services.resume_parser import extract_structured_profile

logger = get_logger(__name__)


def _resolve_resume_text_and_profile(
    db: Session,
    resume: Resume,
    resume_version_id: Optional[uuid.UUID],
) -> tuple[str, StructuredCandidateProfile]:
    if resume_version_id is not None:
        version = get_or_404(db, ResumeVersion, resume_version_id, "ResumeVersion")
        if version.resume_id != resume.id:
            raise BadRequestError(
                f"ResumeVersion '{resume_version_id}' does not belong to Resume '{resume.id}'."
            )
        raw_text = version.content_text
        profile_dict = version.structured_content or resume.parsed_data
    else:
        raw_text = resume.raw_text
        profile_dict = resume.parsed_data

    profile = (
        StructuredCandidateProfile(**profile_dict)
        if profile_dict
        else extract_structured_profile(raw_text)
    )
    return raw_text, profile


def index_resume_for_rag(
    db: Session,
    *,
    resume_id: uuid.UUID,
    current_user: User,
    embedding_client: EmbeddingClient,
    resume_version_id: Optional[uuid.UUID] = None,
) -> ResumeIndexResponse:
    """Chunk and index a user's resume into pgvector."""
    resume = get_or_404(db, Resume, resume_id, "Resume")
    ensure_owner(resume.user_id, current_user.id, "Resume")

    raw_text, profile = _resolve_resume_text_and_profile(
        db, resume, resume_version_id
    )
    with collect_ai_usage() as usage_events:
        chunks = rag_service.index_resume_chunks(
            db,
            resume_id=resume.id,
            raw_text=raw_text,
            embedding_client=embedding_client,
            profile=profile,
            resume_version_id=resume_version_id,
        )
    persist_usage_events(
        db,
        user_id=current_user.id,
        operation="resume_indexing",
        events=usage_events,
    )
    sections = list(dict.fromkeys(chunk.section for chunk in chunks))
    return ResumeIndexResponse(
        resume_id=resume.id,
        resume_version_id=resume_version_id,
        chunks_indexed=len(chunks),
        sections=sections,
    )


def _gather_jd_terms(job: Job, job_match: Optional[JobMatch]) -> List[str]:
    terms: List[str] = []
    if job.extracted_requirements:
        for key in ("required_skills", "preferred_skills", "technologies"):
            terms.extend(job.extracted_requirements.get(key) or [])
    if job_match is not None:
        terms.extend(job_match.matched_skills or [])
        terms.extend(job_match.missing_skills or [])
    return terms


def _refresh_optimization_status(optimization: ResumeOptimization) -> None:
    if optimization.applied_version_id is not None:
        optimization.status = "applied"
        return
    statuses = [c.approval_status for c in optimization.changes]
    if not statuses or all(s == "pending" for s in statuses):
        optimization.status = "pending_review"
    elif any(s == "pending" for s in statuses):
        optimization.status = "partially_reviewed"
    else:
        optimization.status = "reviewed"


def run_resume_optimization(
    db: Session,
    payload: RunOptimizationRequest,
    current_user: User,
    agent: ResumeOptimizationAgent,
    embedding_client: EmbeddingClient,
) -> ResumeOptimization:
    """Index resume if needed, retrieve evidence via pgvector, run Optimization Agent, and persist."""
    resume = get_or_404(db, Resume, payload.resume_id, "Resume")
    ensure_owner(resume.user_id, current_user.id, "Resume")

    job = get_or_404(db, Job, payload.job_id, "Job")
    ensure_owner(job.user_id, current_user.id, "Job")

    raw_text, profile = _resolve_resume_text_and_profile(
        db, resume, payload.resume_version_id
    )

    # Resolve optional or latest JobMatch for additional context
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

    with collect_ai_usage() as usage_events:
        # Auto-index into pgvector if chunks are not yet stored for this resume/version
        chunk_stmt = select(func.count(ResumeChunk.id)).where(
            ResumeChunk.resume_id == resume.id
        )
        if payload.resume_version_id is not None:
            chunk_stmt = chunk_stmt.where(
                ResumeChunk.resume_version_id == payload.resume_version_id
            )
        else:
            chunk_stmt = chunk_stmt.where(ResumeChunk.resume_version_id.is_(None))

        existing_chunk_count = db.scalar(chunk_stmt) or 0
        if existing_chunk_count == 0:
            rag_service.index_resume_chunks(
                db,
                resume_id=resume.id,
                raw_text=raw_text,
                embedding_client=embedding_client,
                profile=profile,
                resume_version_id=payload.resume_version_id,
            )

        query_parts = [job.title, job.description]
        if job_match and job_match.missing_skills:
            query_parts.append("Missing skills: " + ", ".join(job_match.missing_skills))
        retrieved = rag_service.retrieve_relevant_evidence(
            db,
            resume_id=resume.id,
            query_text="\n".join(query_parts),
            embedding_client=embedding_client,
            top_k=payload.top_k_evidence,
            resume_version_id=payload.resume_version_id,
        )

        match_context = (
            {
                "match_score": job_match.match_score,
                "matched_skills": job_match.matched_skills,
                "missing_skills": job_match.missing_skills,
                "analysis_summary": job_match.analysis_summary,
                "recommendations": job_match.recommendations,
            }
            if job_match is not None
            else {}
        )

        result = agent.optimize(
            raw_text=raw_text,
            profile=profile,
            job_title=job.title,
            job_description=job.description,
            retrieved_evidence=retrieved,
            match_analysis_context=match_context,
            jd_terms=_gather_jd_terms(job, job_match),
        )

    optimization = ResumeOptimization(
        user_id=current_user.id,
        resume_id=resume.id,
        base_version_id=payload.resume_version_id,
        job_id=job.id,
        job_match_id=job_match.id if job_match else None,
        status="pending_review",
        summary=result.summary,
        reordered_skills=result.reordered_skills,
        retrieved_evidence=[ev.model_dump(mode="json") for ev in retrieved],
    )
    db.add(optimization)
    db.flush()

    for item in result.validated_changes:
        p = item.proposal
        v = item.validation
        change = OptimizationChange(
            optimization_id=optimization.id,
            category=p.category,
            target_section=p.target_section,
            original_text=p.original_text,
            proposed_text=p.proposed_text,
            supporting_evidence=p.supporting_evidence,
            evidence_chunk_ids=p.evidence_chunk_ids,
            rationale=p.rationale,
            validation_status=v.validation_status,
            validation_notes=v.validation_notes,
            approval_status="pending",
        )
        db.add(change)

    db.commit()
    db.refresh(optimization)
    persist_usage_events(
        db,
        user_id=current_user.id,
        operation="resume_optimization",
        events=usage_events,
    )
    logger.info(
        "Created resume_optimization id=%s changes=%d",
        optimization.id,
        len(optimization.changes),
    )
    return optimization


def list_optimizations(
    db: Session,
    current_user: User,
    resume_id: Optional[uuid.UUID] = None,
    job_id: Optional[uuid.UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[ResumeOptimization]:
    """List optimization runs owned by current_user."""
    stmt = (
        select(ResumeOptimization)
        .where(ResumeOptimization.user_id == current_user.id)
        .order_by(ResumeOptimization.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if resume_id is not None:
        stmt = stmt.where(ResumeOptimization.resume_id == resume_id)
    if job_id is not None:
        stmt = stmt.where(ResumeOptimization.job_id == job_id)
    return list(db.scalars(stmt).all())


def get_optimization(
    db: Session, optimization_id: uuid.UUID, current_user: User
) -> ResumeOptimization:
    """Fetch an optimization run owned by current_user."""
    optimization = get_or_404(
        db, ResumeOptimization, optimization_id, "ResumeOptimization"
    )
    ensure_owner(optimization.user_id, current_user.id, "ResumeOptimization")
    return optimization


def _get_change_for_user(
    db: Session,
    optimization_id: uuid.UUID,
    change_id: uuid.UUID,
    current_user: User,
) -> tuple[ResumeOptimization, OptimizationChange]:
    optimization = get_optimization(db, optimization_id, current_user)
    change = db.scalar(
        select(OptimizationChange).where(
            OptimizationChange.id == change_id,
            OptimizationChange.optimization_id == optimization.id,
        )
    )
    if change is None:
        raise NotFoundError("OptimizationChange", change_id)
    return optimization, change


def accept_change(
    db: Session,
    optimization_id: uuid.UUID,
    change_id: uuid.UUID,
    current_user: User,
) -> OptimizationChange:
    """Approve a single evidence-verified optimization change."""
    optimization, change = _get_change_for_user(
        db, optimization_id, change_id, current_user
    )
    if change.validation_status != "verified":
        raise BadRequestError(
            "Cannot accept this change because it failed evidence validation."
        )

    change.approval_status = "accepted"
    change.reviewed_at = datetime.now(timezone.utc)
    _refresh_optimization_status(optimization)
    db.commit()
    db.refresh(change)
    return change


def reject_change(
    db: Session,
    optimization_id: uuid.UUID,
    change_id: uuid.UUID,
    current_user: User,
) -> OptimizationChange:
    """Reject a single proposed optimization change."""
    optimization, change = _get_change_for_user(
        db, optimization_id, change_id, current_user
    )
    change.approval_status = "rejected"
    change.reviewed_at = datetime.now(timezone.utc)
    _refresh_optimization_status(optimization)
    db.commit()
    db.refresh(change)
    return change


def accept_all_verified(
    db: Session,
    optimization_id: uuid.UUID,
    current_user: User,
) -> ResumeOptimization:
    """Accept every evidence-verified change (skipping rejected_unsupported ones)."""
    optimization = get_optimization(db, optimization_id, current_user)
    now = datetime.now(timezone.utc)
    for change in optimization.changes:
        if change.validation_status == "verified":
            change.approval_status = "accepted"
            change.reviewed_at = now
        elif change.approval_status == "pending":
            change.approval_status = "rejected"
            change.reviewed_at = now

    _refresh_optimization_status(optimization)
    db.commit()
    db.refresh(optimization)
    return optimization


def apply_accepted_changes_as_version(
    db: Session,
    optimization_id: uuid.UUID,
    current_user: User,
    version_label: Optional[str] = None,
) -> ApplyOptimizationResponse:
    """Materialize accepted changes into a new ResumeVersion row."""
    optimization = get_optimization(db, optimization_id, current_user)
    accepted_changes = [
        c
        for c in optimization.changes
        if c.approval_status == "accepted" and c.validation_status == "verified"
    ]
    if not accepted_changes:
        raise BadRequestError(
            "No accepted verified changes found to apply to a new resume version."
        )

    resume = get_or_404(db, Resume, optimization.resume_id, "Resume")
    job = get_or_404(db, Job, optimization.job_id, "Job")
    base_text, base_profile = _resolve_resume_text_and_profile(
        db, resume, optimization.base_version_id
    )

    updated_text = base_text
    updated_profile = copy.deepcopy(base_profile.model_dump())

    for change in accepted_changes:
        orig = change.original_text.strip()
        prop = change.proposed_text.strip()
        if orig and orig in updated_text:
            updated_text = updated_text.replace(orig, prop, 1)
        else:
            updated_text = f"{updated_text}\n\n[{change.target_section}]\n{prop}"

        section_key = change.target_section.lower()
        if section_key in updated_profile and isinstance(
            updated_profile[section_key], list
        ):
            if orig in updated_profile[section_key]:
                idx = updated_profile[section_key].index(orig)
                updated_profile[section_key][idx] = prop

    if optimization.reordered_skills and any(
        c.category == "skills_ordering" for c in accepted_changes
    ):
        updated_profile["skills"] = optimization.reordered_skills

    max_ver = db.scalar(
        select(func.max(ResumeVersion.version_number)).where(
            ResumeVersion.resume_id == resume.id
        )
    )
    next_version_number = (max_ver or 0) + 1
    label = (version_label or f"AI Optimized - {job.title}")[:255]
    notes = (
        f"Applied {len(accepted_changes)} verified optimization changes for job '{job.title}'."
    )

    new_version = ResumeVersion(
        resume_id=resume.id,
        version_number=next_version_number,
        label=label,
        content_text=updated_text,
        structured_content=updated_profile,
        optimization_notes=notes,
        source="ai_optimized",
        is_active=True,
    )
    db.add(new_version)
    db.flush()

    optimization.applied_version_id = new_version.id
    optimization.status = "applied"
    db.commit()
    db.refresh(new_version)

    logger.info(
        "Applied optimization id=%s -> resume_version id=%s (v%d)",
        optimization.id,
        new_version.id,
        new_version.version_number,
    )
    return ApplyOptimizationResponse(
        optimization_id=optimization.id,
        new_version_id=new_version.id,
        version_number=new_version.version_number,
        label=new_version.label,
        applied_change_count=len(accepted_changes),
        content_text=new_version.content_text,
    )
