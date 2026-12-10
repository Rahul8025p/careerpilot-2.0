"""Pydantic schemas for Job endpoints."""

import uuid
from datetime import datetime
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal["saved", "analyzing", "applied", "interviewing", "archived"]


class JobBase(BaseModel):
    title: str = Field(
        ..., min_length=1, max_length=255, examples=["Senior Python Backend Engineer"]
    )
    company: Optional[str] = Field(
        default=None, max_length=255, examples=["Acme Cloud"]
    )
    location: Optional[str] = Field(
        default=None, max_length=255, examples=["Remote"]
    )
    job_url: Optional[str] = Field(
        default=None, max_length=1024, examples=["https://jobs.example.com/123"]
    )
    description: str = Field(..., min_length=1)
    extracted_requirements: Optional[Dict[str, Any]] = None
    status: JobStatus = "saved"


class JobCreate(JobBase):
    """Payload to create a job posting for the authenticated user."""


class JobUpdate(BaseModel):
    """Partial payload to update a job posting."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    company: Optional[str] = Field(default=None, max_length=255)
    location: Optional[str] = Field(default=None, max_length=255)
    job_url: Optional[str] = Field(default=None, max_length=1024)
    description: Optional[str] = Field(default=None, min_length=1)
    extracted_requirements: Optional[Dict[str, Any]] = None
    status: Optional[JobStatus] = None


class JobRead(JobBase):
    """Serialized job posting returned by API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
