"""Deterministic resume file validation, text extraction, and profile parsing."""

import hashlib
import io
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.exceptions import (
    BadRequestError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from app.schemas.resume import StructuredCandidateProfile

ALLOWED_EXTENSIONS = {".pdf": "pdf", ".docx": "docx"}
ALLOWED_MIME_TYPES = {
    "pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    "docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
}

_BULLET_PREFIX_RE = re.compile(r"^[\s•●▪◦\-*–—]+")
_NON_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

_SECTION_PATTERNS: List[Tuple[Optional[str], re.Pattern[str]]] = [
    (
        "education",
        re.compile(
            r"^(?:education|academic background|academic qualifications|educational qualifications|degrees?)$",
            re.IGNORECASE,
        ),
    ),
    (
        "experience",
        re.compile(
            r"^(?:experience|work experience|professional experience|employment history|career history|internships?)$",
            re.IGNORECASE,
        ),
    ),
    (
        "projects",
        re.compile(
            r"^(?:projects|key projects|personal projects|academic projects|selected projects)$",
            re.IGNORECASE,
        ),
    ),
    (
        "skills",
        re.compile(
            r"^(?:skills|technical skills|core competencies|competencies|tech stack|technologies|tools & technologies)$",
            re.IGNORECASE,
        ),
    ),
    (
        "achievements",
        re.compile(
            r"^(?:achievements|accomplishments|awards|honors|honors & awards|awards & achievements)$",
            re.IGNORECASE,
        ),
    ),
    (
        "certifications",
        re.compile(
            r"^(?:certifications?|licenses?|certificates?|licenses & certifications|courses & certifications)$",
            re.IGNORECASE,
        ),
    ),
    # Boundary headers that end the previous tracked section without capturing into it
    (
        None,
        re.compile(
            r"^(?:summary|professional summary|profile|objective|about me|publications?|volunteering|interests|languages|references)$",
            re.IGNORECASE,
        ),
    ),
]


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    base = Path(filename).name
    cleaned = _NON_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or "resume"


def validate_resume_extension(filename: Optional[str]) -> str:
    """Validate that the uploaded file has a .pdf or .docx extension."""
    if not filename:
        raise BadRequestError("Uploaded file must have a valid filename.")

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedMediaTypeError(
            "Unsupported file extension. Only PDF (.pdf) and DOCX (.docx) files are allowed."
        )
    return ALLOWED_EXTENSIONS[ext]


def validate_resume_bytes(
    file_bytes: bytes,
    file_type: str,
    content_type: Optional[str],
    max_size_bytes: int,
) -> None:
    """Validate non-empty payload, max file size, MIME type, and magic bytes."""
    if not file_bytes:
        raise BadRequestError("Uploaded file is empty.")

    if len(file_bytes) > max_size_bytes:
        max_mb = max_size_bytes / (1024 * 1024)
        raise PayloadTooLargeError(
            f"File exceeds maximum allowed size of {max_mb:.1f} MB."
        )

    if content_type:
        normalized_mime = content_type.split(";")[0].strip().lower()
        if normalized_mime and normalized_mime not in ALLOWED_MIME_TYPES[file_type]:
            raise UnsupportedMediaTypeError(
                f"Invalid Content-Type '{normalized_mime}' for .{file_type} file."
            )

    if file_type == "pdf" and not file_bytes.startswith(b"%PDF-"):
        raise UnsupportedMediaTypeError(
            "File content does not match a valid PDF signature."
        )

    if file_type == "docx" and not file_bytes.startswith(b"PK\x03\x04"):
        raise UnsupportedMediaTypeError(
            "File content does not match a valid DOCX archive signature."
        )


def compute_sha256(file_bytes: bytes) -> str:
    """Return hex SHA-256 checksum of file bytes."""
    return hashlib.sha256(file_bytes).hexdigest()


def _normalize_text(raw_text: str) -> str:
    """Normalize line breaks and strip redundant whitespace."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    collapsed = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return collapsed.strip()


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract readable text from all pages of a PDF file."""
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
    except (PdfReadError, Exception) as exc:
        raise BadRequestError("Failed to read PDF file; it may be corrupted.") from exc

    pages_text: List[str] = []
    for page in reader.pages:
        page_text = page.extract_text() or ""
        if page_text.strip():
            pages_text.append(page_text)

    text = _normalize_text("\n\n".join(pages_text))
    if not text:
        raise BadRequestError(
            "No extractable text found in PDF. Scanned image-only PDFs are not supported yet."
        )
    return text


def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract readable text from paragraphs and tables in a DOCX file."""
    try:
        doc = Document(io.BytesIO(file_bytes))
    except Exception as exc:
        raise BadRequestError("Failed to read DOCX file; it may be corrupted.") from exc

    chunks: List[str] = []
    for para in doc.paragraphs:
        if para.text.strip():
            chunks.append(para.text)

    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                chunks.append(" | ".join(row_cells))

    text = _normalize_text("\n".join(chunks))
    if not text:
        raise BadRequestError("No extractable text found in the uploaded DOCX file.")
    return text


def extract_resume_text(file_bytes: bytes, file_type: str) -> str:
    """Dispatch text extraction based on validated file type."""
    if file_type == "pdf":
        return extract_text_from_pdf(file_bytes)
    if file_type == "docx":
        return extract_text_from_docx(file_bytes)
    raise UnsupportedMediaTypeError(f"Unsupported file type: {file_type}")


def _match_section_heading(line: str) -> Tuple[bool, Optional[str]]:
    """Return (is_heading, section_key) if line matches a known resume header."""
    candidate = re.sub(r"[:#*_`]+$", "", line.strip()).lstrip("#*_ ").strip()
    if not candidate or len(candidate) > 60:
        return False, None

    for section_key, pattern in _SECTION_PATTERNS:
        if pattern.match(candidate):
            return True, section_key
    return False, None


def _parse_skills_line(line: str) -> List[str]:
    """Split a skills line into individual normalized skill tokens."""
    cleaned = _BULLET_PREFIX_RE.sub("", line).strip()
    if ":" in cleaned:
        _, remainder = cleaned.split(":", 1)
        cleaned = remainder.strip()

    tokens = re.split(r"[,|;/]+", cleaned)
    return [token.strip() for token in tokens if token.strip()]


def extract_structured_profile(raw_text: str) -> StructuredCandidateProfile:
    """Deterministically segment resume text into a structured candidate profile."""
    buckets: Dict[str, List[str]] = {
        "education": [],
        "experience": [],
        "projects": [],
        "skills": [],
        "achievements": [],
        "certifications": [],
    }
    seen_skills: set[str] = set()
    active_section: Optional[str] = None

    for raw_line in raw_text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue

        is_heading, matched_section = _match_section_heading(stripped)
        if is_heading:
            active_section = matched_section
            continue

        if active_section is None:
            continue

        if active_section == "skills":
            for skill in _parse_skills_line(stripped):
                key = skill.lower()
                if key not in seen_skills:
                    seen_skills.add(key)
                    buckets["skills"].append(skill)
        else:
            cleaned_entry = _BULLET_PREFIX_RE.sub("", stripped).strip()
            if cleaned_entry:
                buckets[active_section].append(cleaned_entry)

    return StructuredCandidateProfile(**buckets)
