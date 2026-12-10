"""User profile CRUD operations with strict self-access isolation."""

import uuid
from typing import List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.logging import get_logger
from app.models.user import User
from app.schemas.user import UserUpdate
from app.services.crud_helpers import apply_partial_update, ensure_owner, get_or_404

logger = get_logger(__name__)


def list_users_for_current_user(db: Session, current_user: User) -> List[User]:
    """Return only the authenticated user's own record for data isolation."""
    user = get_or_404(db, User, current_user.id, "User")
    return [user]


def get_user(db: Session, user_id: uuid.UUID, current_user: User) -> User:
    """Fetch a user profile only if it belongs to current_user."""
    user = get_or_404(db, User, user_id, "User")
    ensure_owner(user.id, current_user.id, "User")
    return user


def update_user(
    db: Session, user_id: uuid.UUID, payload: UserUpdate, current_user: User
) -> User:
    """Update the authenticated user's profile fields."""
    user = get_user(db, user_id, current_user)
    if payload.email:
        normalized_email = payload.email.strip().lower()
        if normalized_email != user.email:
            existing = db.scalar(select(User).where(User.email == normalized_email))
            if existing is not None:
                raise ConflictError(
                    f"User with email '{normalized_email}' already exists."
                )
        payload.email = normalized_email

    apply_partial_update(user, payload)
    db.commit()
    db.refresh(user)
    logger.info("Updated user id=%s", user.id)
    return user


def delete_user(db: Session, user_id: uuid.UUID, current_user: User) -> None:
    """Delete the authenticated user's account and cascade owned data."""
    user = get_user(db, user_id, current_user)
    db.delete(user)
    db.commit()
    logger.info("Deleted user id=%s", user_id)
