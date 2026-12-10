"""Pydantic schemas for Resume and ResumeVersion endpoints."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

ResumeSource = Literal["manual", "ai_optimized"]


class ResumeVersionBase(BaseModel):
    label: Optional[str] = Field(
        default=None, max_length=255, examples=["Initial Version"]
    )
    content_text: str = Field(..., min_length=1)
    structured_content: Optional[Dict[str, Any]] = None
    optimization_notes: Optional[str] = None
    source: ResumeSource = "manual"
    is_active: bool = True


class ResumeVersionCreate(ResumeVersionBase):
    """Payload to create a new version of a resume."""

    version_number: Optional[int] = Field(
        default=None,
        ge=1,
        description="Auto-incremented if omitted.",
    )


class ResumeVersionUpdate(BaseModel):
    """Partial payload to update a resume version."""

    label: Optional[str] = Field(default=None, max_length=255)
    content_text: Optional[str] = Field(default=None, min_length=1)
    structured_content: Optional[Dict[str, Any]] = None
    optimization_notes: Optional[str] = None
    source: Optional[ResumeSource] = None
    is_active: Optional[bool] = None


class ResumeVersionRead(ResumeVersionBase):
    """Serialized resume version returned by API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    resume_id: uuid.UUID
    version_number: int
    created_at: datetime


class StructuredCandidateProfile(BaseModel):
    """Deterministic structured candidate profile extracted from a resume."""

    education: List[str] = Field(default_factory=list)
    experience: List[str] = Field(default_factory=list)
    projects: List[str] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)


class ResumeBase(BaseModel):
    title: str = Field(
        ..., min_length=1, max_length=255, examples=["Backend Engineer Resume"]
    )
    original_filename: Optional[str] = Field(
        default=None, max_length=255, examples=["alex_resume.pdf"]
    )
    file_type: Optional[str] = Field(
        default="text", max_length=50, examples=["pdf", "docx", "text"]
    )
    raw_text: str = Field(..., min_length=1)
    parsed_data: Optional[Dict[str, Any]] = None


class ResumeCreate(ResumeBase):
    """Payload to create a text resume for the authenticated user."""


class ResumeUpdate(BaseModel):
    """Partial payload to update resume metadata or text."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    original_filename: Optional[str] = Field(default=None, max_length=255)
    file_type: Optional[str] = Field(default=None, max_length=50)
    raw_text: Optional[str] = Field(default=None, min_length=1)
    parsed_data: Optional[Dict[str, Any]] = None


class ResumeRead(ResumeBase):
    """Serialized resume returned by API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    mime_type: Optional[str] = None
    file_size_bytes: Optional[int] = None
    storage_path: Optional[str] = None
    checksum_sha256: Optional[str] = None
    created_at: datetime
    updated_at: datetime
