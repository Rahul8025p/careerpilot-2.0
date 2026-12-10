"""Pydantic schemas for authentication endpoints."""

from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.user import UserRead


class RegisterRequest(BaseModel):
    """Payload to register a new candidate account."""

    email: str = Field(
        ...,
        min_length=5,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        examples=["alex.rivera@example.com"],
    )
    password: str = Field(
        ..., min_length=8, max_length=128, examples=["StrongPass123!"]
    )
    full_name: str = Field(
        ..., min_length=1, max_length=255, examples=["Alex Rivera"]
    )
    target_role: Optional[str] = Field(
        default=None, max_length=255, examples=["Senior Backend Engineer"]
    )


class LoginRequest(BaseModel):
    """JSON login payload."""

    email: str = Field(
        ...,
        min_length=5,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        examples=["alex.rivera@example.com"],
    )
    password: str = Field(..., min_length=1, max_length=128)


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead
