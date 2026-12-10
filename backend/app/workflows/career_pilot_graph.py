"""LangGraph supervisor workflow coordinating CareerPilot 2.0's 3 domain agents."""

import time
import uuid
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.agents.interview_prep_agent import InterviewPrepAgent
from app.agents.matching import compare_resume_and_requirements
from app.agents.resume_job_analysis_agent import ResumeJobAnalysisAgent
from app.agents.resume_optimization_agent import ResumeOptimizationAgent
from app.core.llm import EmbeddingClient
from app.core.logging import get_logger
from app.models.interview_prep import InterviewPrepSession
from app.models.job import Job
from app.models.job_match import JobMatch
from app.models.user import User
from app.schemas.analysis import (
    AnalyzeResumeJobRequest,
    ExtractedJobRequirements,
    ResumeJobAnalysisOutput,
)
from app.schemas.interview_prep import (
    CareerPilotWorkflowResponse,
    InterviewPrepOutput,
    SkillGapSummary,
    WorkflowStepLog,
)
from app.schemas.optimization import RunOptimizationRequest
from app.schemas.resume import StructuredCandidateProfile
from app.services import analysis_service, optimization_service

logger = get_logger(__name__)

PIPELINE_STEPS = [
    "resume_job_analysis",
    "skill_gap_analysis",
    "resume_optimization",
    "interview_preparation",
]


class CareerPilotState(TypedDict, total=False):
    """Shared state maintained by the LangGraph supervisor."""

    # Inputs
    user_id: str
    resume_id: str
    resume_version_id: Optional[str]
    job_id: str
    raw_text: str
    profile: Dict[str, Any]
    job_title: str
    job_description: str
    questions_per_category: int

    # Persisted artifact IDs & outputs
    job_match_id: Optional[str]
    analysis: Optional[Dict[str, Any]]
    skill_gaps: Optional[Dict[str, Any]]
    optimization_id: Optional[str]
    optimization_summary: Optional[str]
    optimization_verified_changes: Optional[int]
    optimization_rejected_changes: Optional[int]
    interview_prep_id: Optional[str]
    interview_prep: Optional[Dict[str, Any]]

    # Supervisor control & telemetry
    completed_steps: List[str]
    next_step: str
    step_count: int
    max_steps: int
    retry_counts: Dict[str, int]
    max_retries_per_step: int
    failed_step: Optional[str]
    last_error: Optional[str]
    status: str
    execution_trace: List[Dict[str, Any]]


def _route_from_supervisor(state: CareerPilotState) -> str:
    """Conditional edge router driven by the supervisor's next_step decision."""
    next_step = state.get("next_step", "end")
    if next_step in PIPELINE_STEPS:
        return next_step
    return "end"


def build_career_pilot_graph(
    *,
    db: Session,
    current_user: User,
    analysis_agent: ResumeJobAnalysisAgent,
    optimization_agent: ResumeOptimizationAgent,
    interview_agent: InterviewPrepAgent,
    embedding_client: EmbeddingClient,
):
    """Compile a LangGraph StateGraph with a supervisor coordinating the 3 domain agents."""

    def supervisor_node(state: CareerPilotState) -> Dict[str, Any]:
        step_count = state.get("step_count", 0)
        max_steps = state.get("max_steps", 12)
        completed = list(state.get("completed_steps", []))
        retry_counts = dict(state.get("retry_counts", {}))
        trace = list(state.get("execution_trace", []))
        failed_step = state.get("failed_step")

        if step_count >= max_steps:
            msg = (
                f"Workflow stopped after reaching max_steps={max_steps} "
                "to prevent an infinite loop."
            )
            logger.error("Supervisor loop guard triggered: %s", msg)
            return {
                "status": "failed",
                "next_step": "end",
                "last_error": msg,
            }

        if failed_step:
            retries_so_far = retry_counts.get(failed_step, 0)
            max_retries = state.get("max_retries_per_step", 1)
            if retries_so_far < max_retries:
                retry_counts[failed_step] = retries_so_far + 1
                logger.warning(
                    "Supervisor scheduling retry %d/%d for step=%s (error=%s)",
                    retry_counts[failed_step],
                    max_retries,
                    failed_step,
                    state.get("last_error"),
                )
                trace.append(
                    WorkflowStepLog(
                        step=failed_step,
                        status="retrying",
                        attempt=retry_counts[failed_step] + 1,
                        duration_ms=0.0,
                        detail=state.get("last_error"),
                    ).model_dump()
                )
                return {
                    "retry_counts": retry_counts,
                    "failed_step": None,
                    "last_error": None,
                    "next_step": failed_step,
                    "step_count": step_count + 1,
                    "execution_trace": trace,
                }

            logger.error(
                "Supervisor halting workflow: step=%s failed after %d retries (%s)",
                failed_step,
                retries_so_far,
                state.get("last_error"),
            )
            return {
                "status": "failed",
                "next_step": "end",
            }

        for step_name in PIPELINE_STEPS:
            if step_name not in completed:
                logger.info(
                    "Supervisor routing to next_step=%s (step_count=%d)",
                    step_name,
                    step_count + 1,
                )
                return {
                    "next_step": step_name,
                    "step_count": step_count + 1,
                }

        logger.info("Supervisor finished all workflow steps cleanly.")
        return {
            "status": "completed",
            "next_step": "end",
        }

    def resume_job_analysis_node(state: CareerPilotState) -> Dict[str, Any]:
        step = "resume_job_analysis"
        attempt = state.get("retry_counts", {}).get(step, 0) + 1
        start = time.perf_counter()
        trace = list(state.get("execution_trace", []))

        try:
            req = AnalyzeResumeJobRequest(
                resume_id=uuid.UUID(state["resume_id"]),
                job_id=uuid.UUID(state["job_id"]),
                resume_version_id=(
                    uuid.UUID(state["resume_version_id"])
                    if state.get("resume_version_id")
                    else None
                ),
            )
            resp = analysis_service.run_resume_job_analysis(
                db, req, current_user, analysis_agent
            )
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            trace.append(
                WorkflowStepLog(
                    step=step,
                    status="completed",
                    attempt=attempt,
                    duration_ms=elapsed_ms,
                    detail=f"match_score={resp.analysis.match_score}",
                ).model_dump()
            )
            return {
                "job_match_id": str(resp.job_match_id),
                "analysis": resp.analysis.model_dump(),
                "completed_steps": [*state.get("completed_steps", []), step],
                "failed_step": None,
                "last_error": None,
                "execution_trace": trace,
            }
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.error("Workflow step=%s failed (attempt=%d): %s", step, attempt, exc)
            trace.append(
                WorkflowStepLog(
                    step=step,
                    status="failed",
                    attempt=attempt,
                    duration_ms=elapsed_ms,
                    detail=str(exc),
                ).model_dump()
            )
            return {
                "failed_step": step,
                "last_error": str(exc),
                "execution_trace": trace,
            }

    def skill_gap_analysis_node(state: CareerPilotState) -> Dict[str, Any]:
        step = "skill_gap_analysis"
        attempt = state.get("retry_counts", {}).get(step, 0) + 1
        start = time.perf_counter()
        trace = list(state.get("execution_trace", []))

        try:
            analysis = ResumeJobAnalysisOutput(**(state.get("analysis") or {}))
            profile = StructuredCandidateProfile(**(state.get("profile") or {}))
            comparison = compare_resume_and_requirements(
                profile, ExtractedJobRequirements(**analysis.job_requirements.model_dump())
            )
            prioritized = [
                *comparison.missing_required,
                *comparison.missing_technologies,
                *comparison.missing_preferred,
            ]
            gap_summary = (
                f"Identified {len(comparison.missing_required)} missing required skills, "
                f"{len(comparison.missing_technologies)} missing technologies, and "
                f"{len(comparison.missing_preferred)} missing preferred skills."
            )
            gaps = SkillGapSummary(
                missing_required_skills=comparison.missing_required,
                missing_technologies=comparison.missing_technologies,
                missing_preferred_skills=comparison.missing_preferred,
                prioritized_gaps=list(dict.fromkeys(prioritized)),
                gap_summary=gap_summary,
            )
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            trace.append(
                WorkflowStepLog(
                    step=step,
                    status="completed",
                    attempt=attempt,
                    duration_ms=elapsed_ms,
                    detail=gap_summary,
                ).model_dump()
            )
            return {
                "skill_gaps": gaps.model_dump(),
                "completed_steps": [*state.get("completed_steps", []), step],
                "failed_step": None,
                "last_error": None,
                "execution_trace": trace,
            }
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.error("Workflow step=%s failed: %s", step, exc)
            trace.append(
                WorkflowStepLog(
                    step=step,
                    status="failed",
                    attempt=attempt,
                    duration_ms=elapsed_ms,
                    detail=str(exc),
                ).model_dump()
            )
            return {
                "failed_step": step,
                "last_error": str(exc),
                "execution_trace": trace,
            }

    def resume_optimization_node(state: CareerPilotState) -> Dict[str, Any]:
        step = "resume_optimization"
        attempt = state.get("retry_counts", {}).get(step, 0) + 1
        start = time.perf_counter()
        trace = list(state.get("execution_trace", []))

        try:
            req = RunOptimizationRequest(
                resume_id=uuid.UUID(state["resume_id"]),
                job_id=uuid.UUID(state["job_id"]),
                resume_version_id=(
                    uuid.UUID(state["resume_version_id"])
                    if state.get("resume_version_id")
                    else None
                ),
                job_match_id=(
                    uuid.UUID(state["job_match_id"])
                    if state.get("job_match_id")
                    else None
                ),
            )
            opt = optimization_service.run_resume_optimization(
                db, req, current_user, optimization_agent, embedding_client
            )
            verified_count = sum(
                1 for c in opt.changes if c.validation_status == "verified"
            )
            rejected_count = len(opt.changes) - verified_count
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            trace.append(
                WorkflowStepLog(
                    step=step,
                    status="completed",
                    attempt=attempt,
                    duration_ms=elapsed_ms,
                    detail=f"verified={verified_count}, rejected={rejected_count}",
                ).model_dump()
            )
            return {
                "optimization_id": str(opt.id),
                "optimization_summary": opt.summary,
                "optimization_verified_changes": verified_count,
                "optimization_rejected_changes": rejected_count,
                "completed_steps": [*state.get("completed_steps", []), step],
                "failed_step": None,
                "last_error": None,
                "execution_trace": trace,
            }
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.error("Workflow step=%s failed (attempt=%d): %s", step, attempt, exc)
            trace.append(
                WorkflowStepLog(
                    step=step,
                    status="failed",
                    attempt=attempt,
                    duration_ms=elapsed_ms,
                    detail=str(exc),
                ).model_dump()
            )
            return {
                "failed_step": step,
                "last_error": str(exc),
                "execution_trace": trace,
            }

    def interview_preparation_node(state: CareerPilotState) -> Dict[str, Any]:
        step = "interview_preparation"
        attempt = state.get("retry_counts", {}).get(step, 0) + 1
        start = time.perf_counter()
        trace = list(state.get("execution_trace", []))

        try:
            profile = StructuredCandidateProfile(**(state.get("profile") or {}))
            analysis_dict = state.get("analysis") or {}
            gaps_dict = state.get("skill_gaps") or {}

            prep_output = interview_agent.generate(
                profile=profile,
                job_title=state["job_title"],
                job_description=state["job_description"],
                match_score=analysis_dict.get("match_score"),
                analysis_summary=analysis_dict.get("analysis_summary"),
                missing_skills=gaps_dict.get("prioritized_gaps")
                or analysis_dict.get("missing_skills")
                or [],
                relevant_projects=analysis_dict.get("relevant_projects") or [],
                questions_per_category=state.get("questions_per_category", 3),
            )

            session_row = InterviewPrepSession(
                user_id=current_user.id,
                resume_id=uuid.UUID(state["resume_id"]),
                resume_version_id=(
                    uuid.UUID(state["resume_version_id"])
                    if state.get("resume_version_id")
                    else None
                ),
                job_id=uuid.UUID(state["job_id"]),
                job_match_id=(
                    uuid.UUID(state["job_match_id"])
                    if state.get("job_match_id")
                    else None
                ),
                prep_data=prep_output.model_dump(),
            )
            db.add(session_row)
            db.commit()
            db.refresh(session_row)

            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            trace.append(
                WorkflowStepLog(
                    step=step,
                    status="completed",
                    attempt=attempt,
                    duration_ms=elapsed_ms,
                    detail="interview_prep_generated",
                ).model_dump()
            )
            return {
                "interview_prep_id": str(session_row.id),
                "interview_prep": prep_output.model_dump(),
                "completed_steps": [*state.get("completed_steps", []), step],
                "failed_step": None,
                "last_error": None,
                "execution_trace": trace,
            }
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.error("Workflow step=%s failed (attempt=%d): %s", step, attempt, exc)
            trace.append(
                WorkflowStepLog(
                    step=step,
                    status="failed",
                    attempt=attempt,
                    duration_ms=elapsed_ms,
                    detail=str(exc),
                ).model_dump()
            )
            return {
                "failed_step": step,
                "last_error": str(exc),
                "execution_trace": trace,
            }

    graph = StateGraph(CareerPilotState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("resume_job_analysis", resume_job_analysis_node)
    graph.add_node("skill_gap_analysis", skill_gap_analysis_node)
    graph.add_node("resume_optimization", resume_optimization_node)
    graph.add_node("interview_preparation", interview_preparation_node)

    graph.set_entry_point("supervisor")
    graph.add_conditional_edges(
        "supervisor",
        _route_from_supervisor,
        {
            "resume_job_analysis": "resume_job_analysis",
            "skill_gap_analysis": "skill_gap_analysis",
            "resume_optimization": "resume_optimization",
            "interview_preparation": "interview_preparation",
            "end": END,
        },
    )
    for worker in PIPELINE_STEPS:
        graph.add_edge(worker, "supervisor")

    return graph.compile()


def execute_career_pilot_workflow(
    *,
    db: Session,
    current_user: User,
    resume_id: uuid.UUID,
    job_id: uuid.UUID,
    resume_version_id: Optional[uuid.UUID],
    raw_text: str,
    profile: StructuredCandidateProfile,
    job: Job,
    questions_per_category: int,
    max_retries_per_step: int,
    max_steps: int,
    analysis_agent: ResumeJobAnalysisAgent,
    optimization_agent: ResumeOptimizationAgent,
    interview_agent: InterviewPrepAgent,
    embedding_client: EmbeddingClient,
) -> CareerPilotWorkflowResponse:
    """Invoke the compiled LangGraph workflow and return structured final results."""
    compiled = build_career_pilot_graph(
        db=db,
        current_user=current_user,
        analysis_agent=analysis_agent,
        optimization_agent=optimization_agent,
        interview_agent=interview_agent,
        embedding_client=embedding_client,
    )

    initial_state: CareerPilotState = {
        "user_id": str(current_user.id),
        "resume_id": str(resume_id),
        "resume_version_id": str(resume_version_id) if resume_version_id else None,
        "job_id": str(job_id),
        "raw_text": raw_text,
        "profile": profile.model_dump(),
        "job_title": job.title,
        "job_description": job.description,
        "questions_per_category": questions_per_category,
        "completed_steps": [],
        "retry_counts": {},
        "step_count": 0,
        "max_steps": max_steps,
        "max_retries_per_step": max_retries_per_step,
        "failed_step": None,
        "last_error": None,
        "status": "running",
        "execution_trace": [],
    }

    logger.info(
        "Starting LangGraph CareerPilot workflow resume_id=%s job_id=%s",
        resume_id,
        job_id,
    )
    final_state = compiled.invoke(
        initial_state,
        config={"recursion_limit": max_steps * 2 + 10},
    )

    return CareerPilotWorkflowResponse(
        status="completed" if final_state.get("status") == "completed" else "failed",
        completed_steps=final_state.get("completed_steps", []),
        retry_counts=final_state.get("retry_counts", {}),
        execution_trace=[
            WorkflowStepLog(**item)
            for item in final_state.get("execution_trace", [])
        ],
        error_message=final_state.get("last_error"),
        job_match_id=(
            uuid.UUID(final_state["job_match_id"])
            if final_state.get("job_match_id")
            else None
        ),
        optimization_id=(
            uuid.UUID(final_state["optimization_id"])
            if final_state.get("optimization_id")
            else None
        ),
        interview_prep_id=(
            uuid.UUID(final_state["interview_prep_id"])
            if final_state.get("interview_prep_id")
            else None
        ),
        analysis=(
            ResumeJobAnalysisOutput(**final_state["analysis"])
            if final_state.get("analysis")
            else None
        ),
        skill_gaps=(
            SkillGapSummary(**final_state["skill_gaps"])
            if final_state.get("skill_gaps")
            else None
        ),
        optimization_summary=final_state.get("optimization_summary"),
        optimization_verified_changes=final_state.get(
            "optimization_verified_changes"
        ),
        optimization_rejected_changes=final_state.get(
            "optimization_rejected_changes"
        ),
        interview_prep=(
            InterviewPrepOutput(**final_state["interview_prep"])
            if final_state.get("interview_prep")
            else None
        ),
    )
