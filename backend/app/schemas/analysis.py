"""Pydantic schemas for the Resume & Job Analysis Agent and API endpoint."""

import uuid
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class ExtractedJobRequirements(BaseModel):
    """Structured requirements extracted from an unstructured job description."""

    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    technologies: List[str] = Field(default_factory=list)
    experience_requirements: List[str] = Field(default_factory=list)
    education_requirements: List[str] = Field(default_factory=list)


class ScoreBreakdown(BaseModel):
    """Transparent deterministic breakdown explaining the job-match score."""

    overall_score: float = Field(..., ge=0.0, le=100.0)
    required_skills_score: float = Field(..., ge=0.0, le=100.0)
    technologies_score: float = Field(..., ge=0.0, le=100.0)
    preferred_skills_score: float = Field(..., ge=0.0, le=100.0)
    weights_used: Dict[str, float] = Field(default_factory=dict)
    explanation: str


class RelevantProject(BaseModel):
    """A candidate project highlighted as relevant to the target job."""

    project: str
    relevance_reason: str
    matched_requirements: List[str] = Field(default_factory=list)


class QualitativeEvaluation(BaseModel):
    """Structured qualitative comparison produced by the LLM."""

    relevant_projects: List[RelevantProject] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    analysis_summary: str
    recommendations: List[str] = Field(default_factory=list)


class ResumeJobAnalysisOutput(BaseModel):
    """Complete structured output from the Resume & Job Analysis Agent."""

    job_requirements: ExtractedJobRequirements
    matching_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    relevant_projects: List[RelevantProject] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    match_score: float = Field(..., ge=0.0, le=100.0)
    score_breakdown: ScoreBreakdown
    analysis_summary: str
    recommendations: List[str] = Field(default_factory=list)


class AnalyzeResumeJobRequest(BaseModel):
    """API request body to run Resume & Job Analysis for saved records."""

    resume_id: uuid.UUID
    job_id: uuid.UUID
    resume_version_id: Optional[uuid.UUID] = None


class AnalyzeResumeJobResponse(BaseModel):
    """API response returning persisted JobMatch ID and structured analysis."""

    job_match_id: uuid.UUID
    resume_id: uuid.UUID
    resume_version_id: Optional[uuid.UUID] = None
    job_id: uuid.UUID
    analysis: ResumeJobAnalysisOutput
