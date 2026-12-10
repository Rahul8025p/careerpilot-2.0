"""Pydantic schemas for JobMatch endpoints."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

JobMatchStatus = Literal["pending", "analyzed", "failed"]


class JobMatchBase(BaseModel):
    match_score: Optional[float] = Field(
        default=None, ge=0.0, le=100.0, examples=[82.5]
    )
    status: JobMatchStatus = "pending"
    matched_skills: Optional[List[str]] = Field(
        default=None, examples=[["Python", "FastAPI", "PostgreSQL"]]
    )
    missing_skills: Optional[List[str]] = Field(
        default=None, examples=[["Kubernetes", "Terraform"]]
    )
    analysis_summary: Optional[str] = None
    recommendations: Optional[Dict[str, Any]] = None


class JobMatchCreate(JobMatchBase):
    """Payload to create a resume-to-job match record."""

    resume_id: uuid.UUID
    resume_version_id: Optional[uuid.UUID] = None
    job_id: uuid.UUID


class JobMatchUpdate(BaseModel):
    """Partial payload to update a job match record."""

    resume_version_id: Optional[uuid.UUID] = None
    match_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    status: Optional[JobMatchStatus] = None
    matched_skills: Optional[List[str]] = None
    missing_skills: Optional[List[str]] = None
    analysis_summary: Optional[str] = None
    recommendations: Optional[Dict[str, Any]] = None


class JobMatchRead(JobMatchBase):
    """Serialized job match returned by API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    resume_id: uuid.UUID
    resume_version_id: Optional[uuid.UUID] = None
    job_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
