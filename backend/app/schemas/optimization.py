"""Pydantic schemas for RAG indexing, Resume Optimization Agent, and human approval."""

import uuid
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

OptimizationCategory = Literal[
    "professional_summary",
    "experience_bullet",
    "project_bullet",
    "skills_ordering",
    "keyword_alignment",
]

ValidationStatus = Literal["verified", "rejected_unsupported"]
ApprovalStatus = Literal["pending", "accepted", "rejected"]
OptimizationRunStatus = Literal[
    "pending_review", "partially_reviewed", "reviewed", "applied"
]


class RetrievedEvidence(BaseModel):
    """A resume chunk retrieved from pgvector semantic search."""

    chunk_id: uuid.UUID
    section: str
    content: str
    similarity_score: float


class ResumeIndexResponse(BaseModel):
    """Response after chunking and indexing a resume into pgvector."""

    resume_id: uuid.UUID
    resume_version_id: Optional[uuid.UUID] = None
    chunks_indexed: int
    sections: List[str]


class ProposedChangeLLM(BaseModel):
    """Single optimization change proposed by the LLM before evidence validation."""

    category: OptimizationCategory
    target_section: str
    original_text: str
    proposed_text: str
    supporting_evidence: str = Field(
        ...,
        description="Verbatim quote from the retrieved resume chunks supporting every claim in proposed_text.",
    )
    evidence_chunk_ids: List[str] = Field(default_factory=list)
    rationale: str


class OptimizationProposalLLM(BaseModel):
    """Structured LLM output for the Resume Optimization Agent."""

    summary: str
    reordered_skills: List[str] = Field(default_factory=list)
    changes: List[ProposedChangeLLM] = Field(default_factory=list)


class OptimizationChangeRead(BaseModel):
    """Serialized optimization change with validation and approval states."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    optimization_id: uuid.UUID
    category: str
    target_section: str
    original_text: str
    proposed_text: str
    supporting_evidence: str
    evidence_chunk_ids: Optional[List[str]] = None
    rationale: str
    validation_status: str
    validation_notes: Optional[str] = None
    approval_status: str
    reviewed_at: Optional[datetime] = None
    created_at: datetime


class ResumeOptimizationRead(BaseModel):
    """Serialized optimization run including retrieved evidence and proposed changes."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    resume_id: uuid.UUID
    base_version_id: Optional[uuid.UUID] = None
    job_id: uuid.UUID
    job_match_id: Optional[uuid.UUID] = None
    applied_version_id: Optional[uuid.UUID] = None
    status: str
    summary: Optional[str] = None
    reordered_skills: Optional[List[str]] = None
    retrieved_evidence: Optional[List[RetrievedEvidence]] = None
    changes: List[OptimizationChangeRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class RunOptimizationRequest(BaseModel):
    """Request to run the Resume Optimization Agent."""

    resume_id: uuid.UUID
    job_id: uuid.UUID
    resume_version_id: Optional[uuid.UUID] = None
    job_match_id: Optional[uuid.UUID] = None
    top_k_evidence: int = Field(default=8, ge=1, le=25)


class AcceptAllRequest(BaseModel):
    """Optional settings when accepting all verified changes."""

    apply_immediately: bool = Field(
        default=True,
        description="When true, automatically creates a new ResumeVersion with the accepted changes.",
    )
    version_label: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Optional label for the newly created ResumeVersion.",
    )


class ApplyOptimizationResponse(BaseModel):
    """Result after storing accepted optimization changes as a new ResumeVersion."""

    optimization_id: uuid.UUID
    new_version_id: uuid.UUID
    version_number: int
    label: Optional[str] = None
    applied_change_count: int
    content_text: str
