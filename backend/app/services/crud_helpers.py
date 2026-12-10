"""Shared database helpers for CRUD services."""

import uuid
from typing import Type, TypeVar

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.exceptions import ForbiddenError, NotFoundError

ModelT = TypeVar("ModelT", bound=Base)


def get_or_404(
    db: Session,
    model: Type[ModelT],
    record_id: uuid.UUID,
    resource_name: str,
) -> ModelT:
    """Fetch a row by primary key or raise NotFoundError."""
    instance = db.get(model, record_id)
    if instance is None:
        raise NotFoundError(resource_name, record_id)
    return instance


def ensure_owner(
    owner_id: uuid.UUID,
    current_user_id: uuid.UUID,
    resource_name: str,
) -> None:
    """Ensure the authenticated user owns the target resource."""
    if owner_id != current_user_id:
        raise ForbiddenError(
            f"You do not have permission to access this {resource_name}."
        )


def apply_partial_update(instance: ModelT, payload: BaseModel) -> ModelT:
    """Apply only fields explicitly provided in a Pydantic update schema."""
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(instance, field, value)
    return instance
