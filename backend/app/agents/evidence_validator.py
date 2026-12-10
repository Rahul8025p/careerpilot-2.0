"""Deterministic evidence validator that rejects unsupported resume optimization claims."""

import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Set, Tuple

from app.agents.matching import _SKILL_ALIASES, normalize_skill
from app.schemas.optimization import ProposedChangeLLM, RetrievedEvidence
from app.schemas.resume import StructuredCandidateProfile

# Common technologies, frameworks, platforms, and credentials checked against resume evidence.
KNOWN_TECH_TERMS: Set[str] = {
    "python",
    "java",
    "javascript",
    "typescript",
    "go",
    "golang",
    "rust",
    "c++",
    "c#",
    "ruby",
    "php",
    "scala",
    "kotlin",
    "swift",
    "sql",
    "nosql",
    "react",
    "react.js",
    "reactjs",
    "next.js",
    "nextjs",
    "vue",
    "vue.js",
    "angular",
    "svelte",
    "html",
    "css",
    "tailwind",
    "node.js",
    "nodejs",
    "express",
    "fastapi",
    "django",
    "flask",
    "spring",
    "spring boot",
    "graphql",
    "grpc",
    "postgresql",
    "postgres",
    "mysql",
    "sqlite",
    "mongodb",
    "redis",
    "elasticsearch",
    "kafka",
    "rabbitmq",
    "celery",
    "docker",
    "kubernetes",
    "k8s",
    "terraform",
    "ansible",
    "aws",
    "amazon web services",
    "azure",
    "gcp",
    "google cloud",
    "github actions",
    "jenkins",
    "ci/cd",
    "linux",
    "nginx",
    "pytorch",
    "tensorflow",
    "scikit-learn",
    "pandas",
    "numpy",
    "spark",
    "airflow",
    "snowflake",
    "databricks",
    "pgvector",
    "langchain",
    "langgraph",
    "openai",
    "microservices",
}

_METRIC_TOKEN_RE = re.compile(
    r"(?<!\w)(?:\$?\d+(?:[.,]\d+)?\s*(?:%|x|\+|k|m|b|ms|s|hrs?|years?|yrs?|users?|requests?|rps|million|billion)?)(?!\w)",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[a-z0-9][a-z0-9.+#/-]*")


@dataclass(frozen=True)
class ValidationOutcome:
    """Result of validating a single proposed optimization change."""

    validation_status: str  # "verified" | "rejected_unsupported"
    validation_notes: str


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _term_present_in_text(term: str, corpus_lower: str) -> bool:
    """Check whether a skill/technology or its canonical alias appears in corpus_lower."""
    raw = term.strip().lower()
    canonical = normalize_skill(raw)
    candidates = {raw, canonical}
    for alias, canon in _SKILL_ALIASES.items():
        if canon == canonical:
            candidates.add(alias)

    for candidate in candidates:
        if not candidate:
            continue
        pattern = rf"(?<![a-z0-9]){re.escape(candidate)}(?![a-z0-9])"
        if re.search(pattern, corpus_lower):
            return True
    return False


def _evidence_is_grounded(
    supporting_evidence: str,
    corpus_lower: str,
    retrieved_chunks: List[RetrievedEvidence],
) -> bool:
    """Verify supporting_evidence actually comes from the candidate's resume/chunks."""
    cleaned = _normalize_whitespace(supporting_evidence)
    if not cleaned:
        return False

    if cleaned in corpus_lower:
        return True

    for chunk in retrieved_chunks:
        if cleaned in _normalize_whitespace(chunk.content):
            return True

    # Token-overlap fallback for punctuation/bullet formatting differences
    ev_tokens = set(_WORD_RE.findall(cleaned))
    if not ev_tokens:
        return False
    corpus_tokens = set(_WORD_RE.findall(corpus_lower))
    overlap = len(ev_tokens & corpus_tokens) / len(ev_tokens)
    return overlap >= 0.75


def _extract_numeric_claims(text: str) -> Set[str]:
    """Extract numeric quantities/metrics from text (ignoring pure year-like 19xx/20xx)."""
    claims: Set[str] = set()
    for match in _METRIC_TOKEN_RE.findall(text):
        token = match.strip().lower()
        if not token or not any(ch.isdigit() for ch in token):
            continue
        # Ignore plain 4-digit calendar years
        if re.fullmatch(r"(?:19|20)\d{2}", token):
            continue
        claims.add(token)
    return claims


def build_resume_corpus(
    raw_text: str,
    profile: StructuredCandidateProfile,
    retrieved_chunks: List[RetrievedEvidence],
) -> str:
    """Build normalized lowercase corpus representing all verified candidate evidence."""
    parts = [
        raw_text,
        *profile.skills,
        *profile.experience,
        *profile.projects,
        *profile.education,
        *profile.achievements,
        *profile.certifications,
        *(chunk.content for chunk in retrieved_chunks),
    ]
    return _normalize_whitespace(" \n ".join(parts))


def validate_proposed_change(
    change: ProposedChangeLLM,
    *,
    raw_text: str,
    profile: StructuredCandidateProfile,
    retrieved_chunks: List[RetrievedEvidence],
    jd_terms: Optional[Iterable[str]] = None,
) -> ValidationOutcome:
    """Deterministically verify that a proposed change introduces no unsupported claims."""
    corpus_lower = build_resume_corpus(raw_text, profile, retrieved_chunks)

    if not _evidence_is_grounded(
        change.supporting_evidence, corpus_lower, retrieved_chunks
    ):
        return ValidationOutcome(
            validation_status="rejected_unsupported",
            validation_notes=(
                "Rejected: cited supporting_evidence could not be matched to the candidate's resume."
            ),
        )

    # Check all known technologies + JD requirement terms mentioned in proposed_text
    terms_to_check: Set[str] = set(KNOWN_TECH_TERMS)
    if jd_terms:
        for term in jd_terms:
            cleaned = term.strip().lower()
            if len(cleaned) >= 2:
                terms_to_check.add(cleaned)

    proposed_lower = _normalize_whitespace(change.proposed_text)
    unsupported_terms: List[str] = []
    seen_canonical: Set[str] = set()

    for term in sorted(terms_to_check):
        if _term_present_in_text(term, proposed_lower):
            canonical = normalize_skill(term)
            if canonical in seen_canonical:
                continue
            seen_canonical.add(canonical)
            if not _term_present_in_text(term, corpus_lower):
                unsupported_terms.append(term)

    if unsupported_terms:
        return ValidationOutcome(
            validation_status="rejected_unsupported",
            validation_notes=(
                "Rejected: unsupported technologies/skills not found in resume evidence: "
                + ", ".join(unsupported_terms)
            ),
        )

    # Check for fabricated numeric metrics not present in original_text or resume corpus
    proposed_metrics = _extract_numeric_claims(change.proposed_text)
    allowed_metrics = _extract_numeric_claims(change.original_text) | _extract_numeric_claims(
        corpus_lower
    )
    fabricated_metrics = sorted(proposed_metrics - allowed_metrics)
    if fabricated_metrics:
        return ValidationOutcome(
            validation_status="rejected_unsupported",
            validation_notes=(
                "Rejected: unsupported numeric metrics not found in resume evidence: "
                + ", ".join(fabricated_metrics)
            ),
        )

    return ValidationOutcome(
        validation_status="verified",
        validation_notes="Verified against candidate resume evidence.",
    )


def filter_verified_skills(
    skills: List[str],
    *,
    raw_text: str,
    profile: StructuredCandidateProfile,
    retrieved_chunks: List[RetrievedEvidence],
) -> Tuple[List[str], List[str]]:
    """Keep only reordered skills that are genuinely present in the resume."""
    corpus_lower = build_resume_corpus(raw_text, profile, retrieved_chunks)
    verified: List[str] = []
    rejected: List[str] = []
    seen: Set[str] = set()

    for skill in skills:
        cleaned = skill.strip()
        if not cleaned:
            continue
        key = normalize_skill(cleaned)
        if key in seen:
            continue
        seen.add(key)
        if _term_present_in_text(cleaned, corpus_lower):
            verified.append(cleaned)
        else:
            rejected.append(cleaned)

    return verified, rejected
