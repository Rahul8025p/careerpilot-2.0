"""Resume & Job Analysis Agent combining structured LLM calls with deterministic scoring."""

import json
import time
from typing import Optional

from app.agents.matching import (
    DeterministicComparisonResult,
    compare_resume_and_requirements,
)
from app.core.llm import LLMClient, OpenAICompatibleLLMClient
from app.core.logging import get_logger
from app.schemas.analysis import (
    ExtractedJobRequirements,
    QualitativeEvaluation,
    ResumeJobAnalysisOutput,
)
from app.schemas.resume import StructuredCandidateProfile

logger = get_logger(__name__)

_JD_EXTRACTION_SYSTEM_PROMPT = (
    "You are an expert technical recruiter and ATS analyst. "
    "Extract structured requirements accurately from the given job description. "
    "Only include skills, technologies, experience, and education explicitly supported by the text. "
    "Separate core required skills from nice-to-have preferred skills, and keep technology names concise."
)

_EVALUATION_SYSTEM_PROMPT = (
    "You are an objective career advisor evaluating candidate-to-job alignment. "
    "Rely strictly on the provided structured candidate profile, extracted job requirements, "
    "and deterministic skill comparison. Do NOT invent projects, metrics, or skills that are not in the profile. "
    "Identify relevant projects, concrete strengths, realistic weaknesses/gaps, a concise summary, "
    "and actionable recommendations."
)


class ResumeJobAnalysisAgent:
    """First CareerPilot 2.0 agent: analyzes a structured resume against a job description."""

    def __init__(self, llm_client: Optional[LLMClient] = None) -> None:
        self.llm_client: LLMClient = llm_client or OpenAICompatibleLLMClient()

    def extract_job_requirements(
        self,
        job_description: str,
        job_title: Optional[str] = None,
    ) -> ExtractedJobRequirements:
        """Use structured LLM output to extract requirements from a job description."""
        title_line = f"Job Title: {job_title}\n" if job_title else ""
        user_prompt = f"{title_line}Job Description:\n{job_description.strip()}"
        return self.llm_client.generate_structured(
            system_prompt=_JD_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=ExtractedJobRequirements,
        )

    def evaluate_qualitative_fit(
        self,
        profile: StructuredCandidateProfile,
        job_description: str,
        requirements: ExtractedJobRequirements,
        comparison: DeterministicComparisonResult,
    ) -> QualitativeEvaluation:
        """Use structured LLM output to assess relevant projects, strengths, and weaknesses."""
        context_payload = {
            "candidate_profile": profile.model_dump(),
            "extracted_job_requirements": requirements.model_dump(),
            "deterministic_match": {
                "matching_skills": comparison.matching_skills,
                "missing_skills": comparison.missing_skills,
                "score_breakdown": comparison.score_breakdown.model_dump(),
            },
            "job_description": job_description.strip(),
        }
        user_prompt = (
            "Evaluate this candidate profile against the job using the deterministic skill comparison:\n"
            f"{json.dumps(context_payload, indent=2)}"
        )
        return self.llm_client.generate_structured(
            system_prompt=_EVALUATION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=QualitativeEvaluation,
        )

    def analyze(
        self,
        profile: StructuredCandidateProfile,
        job_description: str,
        job_title: Optional[str] = None,
    ) -> ResumeJobAnalysisOutput:
        """Run the full 3-step analysis pipeline and return a validated Pydantic output."""
        start = time.perf_counter()
        logger.info(
            "Agent execution started: agent=ResumeJobAnalysisAgent title=%s",
            job_title,
        )
        try:
            requirements = self.extract_job_requirements(
                job_description=job_description,
                job_title=job_title,
            )
            comparison = compare_resume_and_requirements(profile, requirements)
            qualitative = self.evaluate_qualitative_fit(
                profile=profile,
                job_description=job_description,
                requirements=requirements,
                comparison=comparison,
            )

            output = ResumeJobAnalysisOutput(
                job_requirements=requirements,
                matching_skills=comparison.matching_skills,
                missing_skills=comparison.missing_skills,
                relevant_projects=qualitative.relevant_projects,
                strengths=qualitative.strengths,
                weaknesses=qualitative.weaknesses,
                match_score=comparison.score_breakdown.overall_score,
                score_breakdown=comparison.score_breakdown,
                analysis_summary=qualitative.analysis_summary,
                recommendations=qualitative.recommendations,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info(
                "Agent execution completed: agent=ResumeJobAnalysisAgent score=%.1f missing_skills=%d duration_ms=%.2f",
                output.match_score,
                len(output.missing_skills),
                elapsed_ms,
            )
            return output
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "Agent execution failed: agent=ResumeJobAnalysisAgent duration_ms=%.2f error=%s",
                elapsed_ms,
                exc,
            )
            raise
