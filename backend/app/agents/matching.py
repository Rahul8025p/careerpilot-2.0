"""Deterministic skill comparison and explainable score calculation."""

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Set, Tuple

from app.schemas.analysis import ExtractedJobRequirements, ScoreBreakdown
from app.schemas.resume import StructuredCandidateProfile

_SKILL_ALIASES: Dict[str, str] = {
    "postgres": "postgresql",
    "psql": "postgresql",
    "k8s": "kubernetes",
    "js": "javascript",
    "ts": "typescript",
    "py": "python",
    "golang": "go",
    "node": "node.js",
    "nodejs": "node.js",
    "reactjs": "react",
    "nextjs": "next.js",
    "aws": "amazon web services",
    "gcp": "google cloud",
}

_BASE_WEIGHTS: Dict[str, float] = {
    "required_skills": 0.55,
    "technologies": 0.25,
    "preferred_skills": 0.20,
}


@dataclass(frozen=True)
class DeterministicComparisonResult:
    """Intermediate deterministic comparison output."""

    matching_skills: List[str]
    missing_skills: List[str]
    matching_required: List[str]
    missing_required: List[str]
    matching_preferred: List[str]
    missing_preferred: List[str]
    matching_technologies: List[str]
    missing_technologies: List[str]
    score_breakdown: ScoreBreakdown


def normalize_skill(skill: str) -> str:
    """Normalize a skill string and map common shorthand aliases."""
    cleaned = re.sub(r"\s+", " ", skill.strip().lower())
    return _SKILL_ALIASES.get(cleaned, cleaned)


def _dedupe_preserve_order(items: Iterable[str]) -> List[str]:
    seen: Set[str] = set()
    result: List[str] = []
    for item in items:
        stripped = item.strip()
        if not stripped:
            continue
        key = normalize_skill(stripped)
        if key not in seen:
            seen.add(key)
            result.append(stripped)
    return result


def _candidate_corpus(profile: StructuredCandidateProfile) -> Tuple[Set[str], str]:
    """Build normalized skill token set plus searchable lowercase profile text."""
    normalized_skills = {normalize_skill(skill) for skill in profile.skills if skill.strip()}
    corpus_parts = [
        *profile.skills,
        *profile.experience,
        *profile.projects,
        *profile.certifications,
        *profile.education,
        *profile.achievements,
    ]
    corpus_text = " \n ".join(corpus_parts).lower()
    return normalized_skills, corpus_text


def _skill_present_in_candidate(
    target_skill: str,
    candidate_skills: Set[str],
    corpus_text: str,
) -> bool:
    """Check exact normalized skill membership or word-boundary match in resume text."""
    normalized_target = normalize_skill(target_skill)
    if not normalized_target:
        return False

    if normalized_target in candidate_skills:
        return True

    # Check raw lowercased form and canonical alias in the resume corpus
    variants = {target_skill.strip().lower(), normalized_target}
    for alias, canonical in _SKILL_ALIASES.items():
        if canonical == normalized_target:
            variants.add(alias)

    for variant in variants:
        if not variant:
            continue
        pattern = rf"(?<![a-z0-9]){re.escape(variant)}(?![a-z0-9])"
        if re.search(pattern, corpus_text):
            return True
    return False


def _partition_category(
    targets: List[str],
    candidate_skills: Set[str],
    corpus_text: str,
) -> Tuple[List[str], List[str]]:
    matched: List[str] = []
    missing: List[str] = []
    for item in _dedupe_preserve_order(targets):
        if _skill_present_in_candidate(item, candidate_skills, corpus_text):
            matched.append(item)
        else:
            missing.append(item)
    return matched, missing


def _category_pct(matched_count: int, total_count: int) -> float:
    if total_count == 0:
        return 100.0
    return round((matched_count / total_count) * 100.0, 1)


def compare_resume_and_requirements(
    profile: StructuredCandidateProfile,
    requirements: ExtractedJobRequirements,
) -> DeterministicComparisonResult:
    """Deterministically compare candidate profile against extracted JD requirements."""
    candidate_skills, corpus_text = _candidate_corpus(profile)

    matched_req, missing_req = _partition_category(
        requirements.required_skills, candidate_skills, corpus_text
    )
    matched_tech, missing_tech = _partition_category(
        requirements.technologies, candidate_skills, corpus_text
    )
    matched_pref, missing_pref = _partition_category(
        requirements.preferred_skills, candidate_skills, corpus_text
    )

    req_score = _category_pct(len(matched_req), len(matched_req) + len(missing_req))
    tech_score = _category_pct(len(matched_tech), len(matched_tech) + len(missing_tech))
    pref_score = _category_pct(len(matched_pref), len(matched_pref) + len(missing_pref))

    category_totals = {
        "required_skills": (len(matched_req), len(matched_req) + len(missing_req), req_score),
        "technologies": (len(matched_tech), len(matched_tech) + len(missing_tech), tech_score),
        "preferred_skills": (len(matched_pref), len(matched_pref) + len(missing_pref), pref_score),
    }

    active_weight_sum = sum(
        _BASE_WEIGHTS[name]
        for name, (_, total, _) in category_totals.items()
        if total > 0
    )

    if active_weight_sum == 0:
        weights_used = {k: 0.0 for k in _BASE_WEIGHTS}
        overall_score = 0.0
        explanation = (
            "No required skills, technologies, or preferred skills were extracted from the job description."
        )
    else:
        weights_used = {
            name: round(_BASE_WEIGHTS[name] / active_weight_sum, 4)
            if category_totals[name][1] > 0
            else 0.0
            for name in _BASE_WEIGHTS
        }
        overall_score = round(
            sum(
                category_totals[name][2] * weights_used[name]
                for name in _BASE_WEIGHTS
            ),
            1,
        )
        parts = [
            f"{name.replace('_', ' ')}: {matched}/{total} ({round(weights_used[name] * 100)}% weight)"
            for name, (matched, total, _) in category_totals.items()
            if total > 0
        ]
        explanation = f"Matched {', '.join(parts)} -> overall score {overall_score}/100."

    breakdown = ScoreBreakdown(
        overall_score=overall_score,
        required_skills_score=req_score,
        technologies_score=tech_score,
        preferred_skills_score=pref_score,
        weights_used=weights_used,
        explanation=explanation,
    )

    return DeterministicComparisonResult(
        matching_skills=_dedupe_preserve_order(
            [*matched_req, *matched_tech, *matched_pref]
        ),
        missing_skills=_dedupe_preserve_order(
            [*missing_req, *missing_tech, *missing_pref]
        ),
        matching_required=matched_req,
        missing_required=missing_req,
        matching_preferred=matched_pref,
        missing_preferred=missing_pref,
        matching_technologies=matched_tech,
        missing_technologies=missing_tech,
        score_breakdown=breakdown,
    )
