"""Resume Optimization Agent grounded in pgvector-retrieved resume evidence."""

import json
import time
from dataclasses import dataclass
from typing import Iterable, List, Optional

from app.agents.evidence_validator import (
    ValidationOutcome,
    filter_verified_skills,
    validate_proposed_change,
)
from app.core.llm import LLMClient, OpenAICompatibleLLMClient
from app.core.logging import get_logger
from app.schemas.optimization import OptimizationProposalLLM, ProposedChangeLLM, RetrievedEvidence
from app.schemas.resume import StructuredCandidateProfile

logger = get_logger(__name__)

_OPTIMIZATION_SYSTEM_PROMPT = (
    "You are a truthful Resume Optimization Agent. "
    "Improve the candidate's resume for the target job description using ONLY facts, "
    "technologies, projects, roles, achievements, and metrics explicitly present in the "
    "retrieved resume evidence and candidate profile.\n\n"
    "STRICT ANTI-HALLUCINATION RULES:\n"
    "1. NEVER invent experience, projects, technologies, skills, certifications, degrees, or numbers.\n"
    "2. Only improve phrasing, clarity, impact framing, skills ordering, and keyword alignment "
    "when the underlying technology or experience is already evidenced in the resume.\n"
    "3. For EVERY proposed change, include a verbatim `supporting_evidence` quote from the "
    "retrieved resume chunks and list the matching `evidence_chunk_ids`.\n"
    "4. Cover improvements across: professional_summary, experience_bullet, project_bullet, "
    "skills_ordering, and keyword_alignment where appropriate.\n"
    "5. In `reordered_skills`, only reorder existing resume skills to prioritize job-relevant ones; "
    "never add missing skills."
)


@dataclass(frozen=True)
class ValidatedChangeItem:
    """Proposed change paired with its deterministic evidence-validation result."""

    proposal: ProposedChangeLLM
    validation: ValidationOutcome


@dataclass(frozen=True)
class ResumeOptimizationResult:
    """Full output of the Resume Optimization Agent after evidence validation."""

    summary: str
    reordered_skills: List[str]
    rejected_skills: List[str]
    validated_changes: List[ValidatedChangeItem]


class ResumeOptimizationAgent:
    """Second CareerPilot 2.0 agent: proposes evidence-backed resume improvements."""

    def __init__(self, llm_client: Optional[LLMClient] = None) -> None:
        self.llm_client: LLMClient = llm_client or OpenAICompatibleLLMClient()

    def optimize(
        self,
        *,
        raw_text: str,
        profile: StructuredCandidateProfile,
        job_title: str,
        job_description: str,
        retrieved_evidence: List[RetrievedEvidence],
        match_analysis_context: Optional[dict] = None,
        jd_terms: Optional[Iterable[str]] = None,
    ) -> ResumeOptimizationResult:
        """Generate structured optimization proposals and validate every change against evidence."""
        start = time.perf_counter()
        logger.info(
            "Agent execution started: agent=ResumeOptimizationAgent job_title=%s evidence_chunks=%d",
            job_title,
            len(retrieved_evidence),
        )
        try:
            prompt_payload = {
                "target_job": {
                    "title": job_title,
                    "description": job_description.strip(),
                },
                "match_analysis": match_analysis_context or {},
                "candidate_profile": profile.model_dump(),
                "retrieved_resume_evidence": [
                    {
                        "chunk_id": str(ev.chunk_id),
                        "section": ev.section,
                        "content": ev.content,
                        "similarity_score": ev.similarity_score,
                    }
                    for ev in retrieved_evidence
                ],
            }

            proposal = self.llm_client.generate_structured(
                system_prompt=_OPTIMIZATION_SYSTEM_PROMPT,
                user_prompt=(
                    "Propose truthful resume improvements grounded strictly in the retrieved evidence:\n"
                    f"{json.dumps(prompt_payload, indent=2)}"
                ),
                response_model=OptimizationProposalLLM,
            )

            validated_changes: List[ValidatedChangeItem] = []
            for change in proposal.changes:
                outcome = validate_proposed_change(
                    change,
                    raw_text=raw_text,
                    profile=profile,
                    retrieved_chunks=retrieved_evidence,
                    jd_terms=jd_terms,
                )
                validated_changes.append(
                    ValidatedChangeItem(proposal=change, validation=outcome)
                )

            verified_skills, rejected_skills = filter_verified_skills(
                proposal.reordered_skills,
                raw_text=raw_text,
                profile=profile,
                retrieved_chunks=retrieved_evidence,
            )

            verified_count = sum(
                1 for item in validated_changes if item.validation.validation_status == "verified"
            )
            rejected_count = len(validated_changes) - verified_count
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info(
                "Agent execution completed: agent=ResumeOptimizationAgent verified_changes=%d rejected_changes=%d duration_ms=%.2f",
                verified_count,
                rejected_count,
                elapsed_ms,
            )
            return ResumeOptimizationResult(
                summary=proposal.summary,
                reordered_skills=verified_skills,
                rejected_skills=rejected_skills,
                validated_changes=validated_changes,
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "Agent execution failed: agent=ResumeOptimizationAgent duration_ms=%.2f error=%s",
                elapsed_ms,
                exc,
            )
            raise
