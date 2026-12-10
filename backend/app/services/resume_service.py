"""CRUD and upload/parsing operations for Resume and ResumeVersion resources."""

import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, PayloadTooLargeError
from app.core.logging import get_logger
from app.models.resume import Resume, ResumeVersion
from app.models.user import User
from app.schemas.resume import (
    ResumeCreate,
    ResumeUpdate,
    ResumeVersionCreate,
    ResumeVersionUpdate,
)
from app.services.crud_helpers import apply_partial_update, ensure_owner, get_or_404
from app.services.resume_parser import (
    compute_sha256,
    extract_resume_text,
    extract_structured_profile,
    sanitize_filename,
    validate_resume_bytes,
    validate_resume_extension,
)

logger = get_logger(__name__)


def _persist_resume_with_initial_version(
    db: Session,
    *,
    user_id: uuid.UUID,
    title: str,
    raw_text: str,
    parsed_data: Optional[dict],
    original_filename: Optional[str] = None,
    file_type: Optional[str] = "text",
    mime_type: Optional[str] = None,
    file_size_bytes: Optional[int] = None,
    storage_path: Optional[str] = None,
    checksum_sha256: Optional[str] = None,
) -> Resume:
    resume = Resume(
        user_id=user_id,
        title=title,
        original_filename=original_filename,
        file_type=file_type,
        mime_type=mime_type,
        file_size_bytes=file_size_bytes,
        storage_path=storage_path,
        checksum_sha256=checksum_sha256,
        raw_text=raw_text,
        parsed_data=parsed_data,
    )
    db.add(resume)
    db.flush()

    initial_version = ResumeVersion(
        resume_id=resume.id,
        version_number=1,
        label="Initial Version",
        content_text=resume.raw_text,
        structured_content=resume.parsed_data,
        source="manual",
        is_active=True,
    )
    db.add(initial_version)
    db.commit()
    db.refresh(resume)
    return resume


def create_resume(db: Session, payload: ResumeCreate, current_user: User) -> Resume:
    """Create a text-based resume owned by current_user and seed Version 1."""
    parsed_data = payload.parsed_data
    if parsed_data is None:
        parsed_data = extract_structured_profile(payload.raw_text).model_dump()

    resume = _persist_resume_with_initial_version(
        db,
        user_id=current_user.id,
        title=payload.title,
        raw_text=payload.raw_text,
        parsed_data=parsed_data,
        original_filename=payload.original_filename,
        file_type=payload.file_type,
    )
    logger.info(
        "Created resume id=%s user_id=%s with initial version=1",
        resume.id,
        current_user.id,
    )
    return resume


async def upload_resume_file(
    db: Session,
    file: UploadFile,
    current_user: User,
    title: Optional[str] = None,
) -> Resume:
    """Validate, store, extract text, and structure an uploaded PDF or DOCX resume."""
    settings = get_settings()
    file_type = validate_resume_extension(file.filename)

    # Read in chunks with a +1 byte guard to enforce size limits before loading huge files
    max_bytes = settings.MAX_RESUME_FILE_SIZE_BYTES
    chunks: List[bytes] = []
    total_read = 0
    chunk_size = 64 * 1024
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > max_bytes:
            max_mb = max_bytes / (1024 * 1024)
            raise PayloadTooLargeError(
                f"File exceeds maximum allowed size of {max_mb:.1f} MB."
            )
        chunks.append(chunk)

    file_bytes = b"".join(chunks)
    validate_resume_bytes(
        file_bytes=file_bytes,
        file_type=file_type,
        content_type=file.content_type,
        max_size_bytes=max_bytes,
    )

    raw_text = extract_resume_text(file_bytes, file_type)
    structured_profile = extract_structured_profile(raw_text).model_dump()

    safe_name = sanitize_filename(file.filename or f"resume.{file_type}")
    user_upload_dir = Path(settings.UPLOAD_DIR) / str(current_user.id)
    user_upload_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4()}_{safe_name}"
    stored_path = user_upload_dir / stored_filename
    stored_path.write_bytes(file_bytes)

    resume_title = (title or Path(safe_name).stem).strip() or "Uploaded Resume"
    checksum = compute_sha256(file_bytes)

    resume = _persist_resume_with_initial_version(
        db,
        user_id=current_user.id,
        title=resume_title,
        raw_text=raw_text,
        parsed_data=structured_profile,
        original_filename=file.filename,
        file_type=file_type,
        mime_type=file.content_type,
        file_size_bytes=len(file_bytes),
        storage_path=stored_path.as_posix(),
        checksum_sha256=checksum,
    )
    logger.info(
        "Uploaded resume id=%s user_id=%s type=%s size=%d",
        resume.id,
        current_user.id,
        file_type,
        len(file_bytes),
    )
    return resume


def list_resumes(
    db: Session,
    current_user: User,
    limit: int = 50,
    offset: int = 0,
) -> List[Resume]:
    """List resumes belonging exclusively to current_user."""
    stmt = (
        select(Resume)
        .where(Resume.user_id == current_user.id)
        .order_by(Resume.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt).all())


def get_resume(db: Session, resume_id: uuid.UUID, current_user: User) -> Resume:
    """Fetch a single resume if owned by current_user."""
    resume = get_or_404(db, Resume, resume_id, "Resume")
    ensure_owner(resume.user_id, current_user.id, "Resume")
    return resume


def update_resume(
    db: Session, resume_id: uuid.UUID, payload: ResumeUpdate, current_user: User
) -> Resume:
    """Update resume fields owned by current_user."""
    resume = get_resume(db, resume_id, current_user)
    apply_partial_update(resume, payload)
    db.commit()
    db.refresh(resume)
    logger.info("Updated resume id=%s", resume.id)
    return resume


def delete_resume(
    db: Session, resume_id: uuid.UUID, current_user: User
) -> None:
    """Delete a resume owned by current_user."""
    resume = get_resume(db, resume_id, current_user)
    db.delete(resume)
    db.commit()
    logger.info("Deleted resume id=%s", resume_id)


def create_resume_version(
    db: Session,
    resume_id: uuid.UUID,
    payload: ResumeVersionCreate,
    current_user: User,
) -> ResumeVersion:
    """Create a new version snapshot under a resume owned by current_user."""
    get_resume(db, resume_id, current_user)

    version_number = payload.version_number
    if version_number is None:
        max_ver = db.scalar(
            select(func.max(ResumeVersion.version_number)).where(
                ResumeVersion.resume_id == resume_id
            )
        )
        version_number = (max_ver or 0) + 1
    else:
        existing = db.scalar(
            select(ResumeVersion).where(
                ResumeVersion.resume_id == resume_id,
                ResumeVersion.version_number == version_number,
            )
        )
        if existing is not None:
            raise ConflictError(
                f"Version {version_number} already exists for resume '{resume_id}'."
            )

    version_data = payload.model_dump(exclude={"version_number"})
    version = ResumeVersion(
        resume_id=resume_id,
        version_number=version_number,
        **version_data,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    logger.info(
        "Created resume_version id=%s resume_id=%s version=%s",
        version.id,
        resume_id,
        version.version_number,
    )
    return version


def list_resume_versions(
    db: Session, resume_id: uuid.UUID, current_user: User
) -> List[ResumeVersion]:
    """List all versions of a resume owned by current_user."""
    get_resume(db, resume_id, current_user)
    stmt = (
        select(ResumeVersion)
        .where(ResumeVersion.resume_id == resume_id)
        .order_by(ResumeVersion.version_number.asc())
    )
    return list(db.scalars(stmt).all())


def get_resume_version(
    db: Session,
    resume_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User,
) -> ResumeVersion:
    """Fetch a version belonging to a resume owned by current_user."""
    get_resume(db, resume_id, current_user)
    version = db.scalar(
        select(ResumeVersion).where(
            ResumeVersion.id == version_id,
            ResumeVersion.resume_id == resume_id,
        )
    )
    if version is None:
        raise NotFoundError("ResumeVersion", version_id)
    return version


def update_resume_version(
    db: Session,
    resume_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: ResumeVersionUpdate,
    current_user: User,
) -> ResumeVersion:
    """Update a resume version owned by current_user."""
    version = get_resume_version(db, resume_id, version_id, current_user)
    apply_partial_update(version, payload)
    db.commit()
    db.refresh(version)
    logger.info("Updated resume_version id=%s", version.id)
    return version


def delete_resume_version(
    db: Session,
    resume_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User,
) -> None:
    """Delete a resume version owned by current_user."""
    version = get_resume_version(db, resume_id, version_id, current_user)
    db.delete(version)
    db.commit()
    logger.info("Deleted resume_version id=%s", version_id)
