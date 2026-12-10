"""Interview Preparation Agent (Agent 3) generating tailored question banks."""

import json
import time
from typing import Any, Dict, List, Optional

from app.core.llm import LLMClient, OpenAICompatibleLLMClient
from app.core.logging import get_logger
from app.schemas.analysis import RelevantProject
from app.schemas.interview_prep import InterviewPrepOutput
from app.schemas.resume import StructuredCandidateProfile

logger = get_logger(__name__)

_INTERVIEW_PREP_SYSTEM_PROMPT = (
    "You are an expert technical interviewer and career coach. "
    "Generate a tailored interview preparation guide grounded in the candidate's resume, "
    "the target job description, the job-match analysis, the candidate's relevant projects, "
    "and the identified skill gaps.\n\n"
    "REQUIREMENTS:\n"
    "1. Produce 4 distinct categories:\n"
    "   - `technical_questions` (category='technical'): core technical concepts and stack depth.\n"
    "   - `project_questions` (category='project'): deep-dives grounded in the candidate's actual projects.\n"
    "   - `behavioral_questions` (category='behavioral'): STAR-method behavioral scenarios tied to role expectations.\n"
    "   - `missing_skill_questions` (category='missing_skill'): questions probing the candidate's identified missing skills/gaps, "
    "with honest preparation tips on how to bridge the gap truthfully without fabricating experience.\n"
    "2. Never invent projects or skills the candidate does not have.\n"
    "3. Include `why_asked`, `key_points_to_cover`, and `preparation_tip` for every question."
)


class InterviewPrepAgent:
    """Third CareerPilot 2.0 agent: generates targeted interview prep material."""

    def __init__(self, llm_client: Optional[LLMClient] = None) -> None:
        self.llm_client: LLMClient = llm_client or OpenAICompatibleLLMClient()

    def generate(
        self,
        *,
        profile: StructuredCandidateProfile,
        job_title: str,
        job_description: str,
        match_score: Optional[float] = None,
        analysis_summary: Optional[str] = None,
        missing_skills: Optional[List[str]] = None,
        relevant_projects: Optional[List[RelevantProject | Dict[str, Any]]] = None,
        questions_per_category: int = 3,
    ) -> InterviewPrepOutput:
        """Generate technical, project-based, behavioral, and missing-skill questions."""
        start = time.perf_counter()
        logger.info(
            "Agent execution started: agent=InterviewPrepAgent job_title=%s gaps=%d",
            job_title,
            len(missing_skills or []),
        )
        try:
            serialized_projects = [
                p.model_dump() if isinstance(p, RelevantProject) else p
                for p in (relevant_projects or [])
            ]
            payload = {
                "questions_per_category": questions_per_category,
                "target_job": {
                    "title": job_title,
                    "description": job_description.strip(),
                },
                "candidate_resume_profile": profile.model_dump(),
                "job_match_analysis": {
                    "match_score": match_score,
                    "analysis_summary": analysis_summary,
                },
                "identified_skill_gaps": missing_skills or [],
                "relevant_projects": serialized_projects,
            }
            user_prompt = (
                f"Generate {questions_per_category} tailored questions for each of the 4 categories "
                "based on this candidate and job context:\n"
                f"{json.dumps(payload, indent=2)}"
            )

            result = self.llm_client.generate_structured(
                system_prompt=_INTERVIEW_PREP_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=InterviewPrepOutput,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
            total_q = (
                len(result.technical_questions)
                + len(result.project_questions)
                + len(result.behavioral_questions)
                + len(result.missing_skill_questions)
            )
            logger.info(
                "Agent execution completed: agent=InterviewPrepAgent total_questions=%d duration_ms=%.2f",
                total_q,
                elapsed_ms,
            )
            return result
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "Agent execution failed: agent=InterviewPrepAgent duration_ms=%.2f error=%s",
                elapsed_ms,
                exc,
            )
            raise
