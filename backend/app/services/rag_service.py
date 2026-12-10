"""Resume chunking, embedding generation, vector storage, and pgvector retrieval."""

import math
import uuid
from typing import List, Optional, Tuple

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.llm import EmbeddingClient
from app.core.logging import get_logger
from app.models.resume_chunk import ResumeChunk
from app.schemas.optimization import RetrievedEvidence
from app.schemas.resume import StructuredCandidateProfile
from app.services.resume_parser import extract_structured_profile

logger = get_logger(__name__)


def _extract_leading_summary_lines(raw_text: str) -> List[str]:
    """Capture summary/intro lines appearing before major resume sections."""
    lines: List[str] = []
    stop_markers = {
        "education",
        "experience",
        "work experience",
        "professional experience",
        "projects",
        "skills",
        "technical skills",
        "achievements",
        "certifications",
    }
    for line in raw_text.splitlines():
        cleaned = line.strip()
        if not cleaned:
            continue
        if cleaned.rstrip(":").lower() in stop_markers:
            break
        if cleaned.lower() in {"summary", "professional summary", "profile", "objective"}:
            continue
        lines.append(cleaned)
    return lines


def chunk_resume(
    raw_text: str,
    profile: Optional[StructuredCandidateProfile] = None,
) -> List[Tuple[str, str]]:
    """Split a resume into section-tagged semantic evidence chunks."""
    resolved_profile = profile or extract_structured_profile(raw_text)
    chunks: List[Tuple[str, str]] = []

    leading_lines = _extract_leading_summary_lines(raw_text)
    if leading_lines:
        # Keep non-trivial summary/header text as a summary chunk
        summary_block = " | ".join(leading_lines)
        chunks.append(("summary", summary_block))

    for section_name in ("experience", "projects", "education", "achievements", "certifications"):
        entries = getattr(resolved_profile, section_name, [])
        for entry in entries:
            cleaned = entry.strip()
            if cleaned:
                chunks.append((section_name, cleaned))

    if resolved_profile.skills:
        chunks.append(("skills", "Skills: " + ", ".join(resolved_profile.skills)))

    # Fallback if resume had no recognized headers
    if not chunks:
        paragraphs = [p.strip() for p in raw_text.split("\n\n") if p.strip()]
        for para in paragraphs:
            chunks.append(("general", para))

    return chunks


def _cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def index_resume_chunks(
    db: Session,
    *,
    resume_id: uuid.UUID,
    raw_text: str,
    embedding_client: EmbeddingClient,
    profile: Optional[StructuredCandidateProfile] = None,
    resume_version_id: Optional[uuid.UUID] = None,
) -> List[ResumeChunk]:
    """Chunk a resume, generate embeddings, and store vectors in resume_chunks."""
    chunks = chunk_resume(raw_text, profile=profile)
    if not chunks:
        return []

    texts = [content for _, content in chunks]
    vectors = embedding_client.embed_texts(texts)

    # Remove previous chunks for the same resume + version scope so re-indexing is idempotent
    del_stmt = delete(ResumeChunk).where(ResumeChunk.resume_id == resume_id)
    if resume_version_id is not None:
        del_stmt = del_stmt.where(ResumeChunk.resume_version_id == resume_version_id)
    else:
        del_stmt = del_stmt.where(ResumeChunk.resume_version_id.is_(None))
    db.execute(del_stmt)

    stored_chunks: List[ResumeChunk] = []
    for idx, ((section, content), vector) in enumerate(zip(chunks, vectors)):
        chunk = ResumeChunk(
            resume_id=resume_id,
            resume_version_id=resume_version_id,
            chunk_index=idx,
            section=section,
            content=content,
            embedding=vector,
        )
        db.add(chunk)
        stored_chunks.append(chunk)

    db.commit()
    for chunk in stored_chunks:
        db.refresh(chunk)

    logger.info(
        "Indexed %d chunks for resume_id=%s version_id=%s",
        len(stored_chunks),
        resume_id,
        resume_version_id,
    )
    return stored_chunks


def retrieve_relevant_evidence(
    db: Session,
    *,
    resume_id: uuid.UUID,
    query_text: str,
    embedding_client: EmbeddingClient,
    top_k: int = 8,
    resume_version_id: Optional[uuid.UUID] = None,
) -> List[RetrievedEvidence]:
    """Retrieve top-k semantically similar resume chunks using pgvector cosine distance."""
    query_vectors = embedding_client.embed_texts([query_text])
    if not query_vectors:
        return []
    query_vector = query_vectors[0]

    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"

    if dialect_name == "postgresql":
        distance_expr = ResumeChunk.embedding.cosine_distance(query_vector)
        stmt = select(ResumeChunk, distance_expr.label("distance")).where(
            ResumeChunk.resume_id == resume_id
        )
        if resume_version_id is not None:
            stmt = stmt.where(ResumeChunk.resume_version_id == resume_version_id)
        else:
            stmt = stmt.where(ResumeChunk.resume_version_id.is_(None))
        stmt = stmt.order_by(distance_expr.asc()).limit(top_k)
        rows = db.execute(stmt).all()
        return [
            RetrievedEvidence(
                chunk_id=chunk.id,
                section=chunk.section,
                content=chunk.content,
                similarity_score=round(max(0.0, 1.0 - float(distance)), 4),
            )
            for chunk, distance in rows
        ]

    # Non-PostgreSQL fallback (used by SQLite in-memory unit tests)
    stmt = select(ResumeChunk).where(ResumeChunk.resume_id == resume_id)
    if resume_version_id is not None:
        stmt = stmt.where(ResumeChunk.resume_version_id == resume_version_id)
    else:
        stmt = stmt.where(ResumeChunk.resume_version_id.is_(None))
    chunks = list(db.scalars(stmt).all())

    scored = [
        (
            chunk,
            _cosine_similarity(query_vector, list(chunk.embedding)),
        )
        for chunk in chunks
    ]
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return [
        RetrievedEvidence(
            chunk_id=chunk.id,
            section=chunk.section,
            content=chunk.content,
            similarity_score=round(sim, 4),
        )
        for chunk, sim in scored[:top_k]
    ]
