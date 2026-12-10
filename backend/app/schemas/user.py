"""Pydantic schemas for User endpoints."""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class UserBase(BaseModel):
    email: str = Field(
        ...,
        min_length=5,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        examples=["alex.rivera@example.com"],
    )
    full_name: str = Field(
        ..., min_length=1, max_length=255, examples=["Alex Rivera"]
    )
    target_role: Optional[str] = Field(
        default=None, max_length=255, examples=["Senior Backend Engineer"]
    )


class UserCreate(UserBase):
    """Payload to create a new user."""


class UserUpdate(BaseModel):
    """Partial payload to update an existing user."""

    email: Optional[str] = Field(
        default=None,
        min_length=5,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    target_role: Optional[str] = Field(default=None, max_length=255)


class UserRead(UserBase):
    """Serialized user returned by API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime
