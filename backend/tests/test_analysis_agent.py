"""Tests for deterministic matching logic, structured LLM retry handling, and Analysis Agent."""

import json
from typing import Type

import pytest
from fastapi.testclient import TestClient

from app.agents.matching import compare_resume_and_requirements
from app.agents.resume_job_analysis_agent import ResumeJobAnalysisAgent
from app.api.routes.analysis import get_analysis_agent
from app.core.config import Settings
from app.core.exceptions import ExternalServiceError, ServiceUnavailableError
from app.core.llm import OpenAICompatibleLLMClient
from app.schemas.analysis import (
    ExtractedJobRequirements,
    QualitativeEvaluation,
    RelevantProject,
)
from app.schemas.resume import StructuredCandidateProfile
from tests.conftest import register_and_login


class FakeLLMClient:
    """Deterministic test double returning schema-validated structured outputs."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        return "ok"

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: Type,
    ):
        self.calls.append(response_model.__name__)
        if response_model is ExtractedJobRequirements:
            return ExtractedJobRequirements(
                required_skills=["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
                preferred_skills=["GraphQL", "Redis"],
                technologies=["Docker", "AWS"],
                experience_requirements=["3+ years building Python backend APIs"],
                education_requirements=["B.S. in Computer Science or equivalent"],
            )
        if response_model is QualitativeEvaluation:
            return QualitativeEvaluation(
                relevant_projects=[
                    RelevantProject(
                        project="CareerPilot: Built resume analyzer API using FastAPI.",
                        relevance_reason="Demonstrates FastAPI + PostgreSQL backend delivery.",
                        matched_requirements=["Python", "FastAPI", "PostgreSQL"],
                    )
                ],
                strengths=[
                    "Strong hands-on Python, FastAPI, and PostgreSQL experience.",
                    "Production container experience with Docker.",
                ],
                weaknesses=[
                    "Missing Kubernetes orchestration experience.",
                    "No listed GraphQL or Redis background.",
                ],
                analysis_summary=(
                    "Solid backend Python match; candidate meets core API and database "
                    "requirements while lacking Kubernetes and preferred caching skills."
                ),
                recommendations=[
                    "Highlight Docker deployment workflows prominently.",
                    "Add a small Kubernetes + Redis project or lab to bridge gaps.",
                ],
            )
        raise AssertionError(f"Unexpected schema requested: {response_model}")


def test_deterministic_matching_and_scoring() -> None:
    profile = StructuredCandidateProfile(
        education=["B.S. in Computer Science"],
        experience=["Built microservices with Postgres and Docker containers."],
        projects=["API Gateway in Python and FastAPI"],
        skills=["Python", "FastAPI", "K8s"],
    )
    requirements = ExtractedJobRequirements(
        required_skills=["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
        preferred_skills=["Redis", "GraphQL"],
        technologies=["Docker", "Terraform"],
    )

    result = compare_resume_and_requirements(profile, requirements)

    # All 4 required skills matched via skills list + alias (Postgres/K8s)
    assert result.matching_required == [
        "Python",
        "FastAPI",
        "PostgreSQL",
        "Kubernetes",
    ]
    assert result.missing_required == []

    # 1/2 technologies matched (Docker found in experience), 0/2 preferred matched
    assert result.matching_technologies == ["Docker"]
    assert result.missing_technologies == ["Terraform"]
    assert result.missing_preferred == ["Redis", "GraphQL"]

    # Score = 100*0.55 + 50*0.25 + 0*0.20 = 67.5
    assert result.score_breakdown.required_skills_score == 100.0
    assert result.score_breakdown.technologies_score == 50.0
    assert result.score_breakdown.preferred_skills_score == 0.0
    assert result.score_breakdown.overall_score == 67.5
    assert "67.5/100" in result.score_breakdown.explanation


def test_deterministic_weight_renormalization_when_category_empty() -> None:
    profile = StructuredCandidateProfile(skills=["Python"])
    requirements = ExtractedJobRequirements(
        required_skills=["Python", "Go"],
        preferred_skills=[],
        technologies=[],
    )

    result = compare_resume_and_requirements(profile, requirements)
    # Only required_skills has items -> re-normalized to 100% weight -> 50.0 score
    assert result.score_breakdown.overall_score == 50.0
    assert result.score_breakdown.weights_used["required_skills"] == 1.0


def test_llm_structured_output_corrective_retry(monkeypatch) -> None:
    settings = Settings(LLM_API_KEY="test-key", LLM_MAX_RETRIES=0)
    llm = OpenAICompatibleLLMClient(settings=settings)

    responses = iter(
        [
            "not valid json at all",
            json.dumps(
                {
                    "required_skills": ["Python"],
                    "preferred_skills": [],
                    "technologies": ["FastAPI"],
                    "experience_requirements": ["2+ years"],
                    "education_requirements": [],
                }
            ),
        ]
    )
    monkeypatch.setattr(llm, "_post_chat_completion", lambda *args, **kwargs: next(responses))

    parsed = llm.generate_structured("sys", "usr", ExtractedJobRequirements)
    assert parsed.required_skills == ["Python"]
    assert parsed.technologies == ["FastAPI"]


def test_llm_structured_output_raises_after_invalid_retries(monkeypatch) -> None:
    settings = Settings(LLM_API_KEY="test-key", LLM_MAX_RETRIES=0)
    llm = OpenAICompatibleLLMClient(settings=settings)
    monkeypatch.setattr(llm, "_post_chat_completion", lambda *args, **kwargs: "{bad json")

    with pytest.raises(ExternalServiceError):
        llm.generate_structured("sys", "usr", ExtractedJobRequirements)


def test_llm_missing_api_key_raises_service_unavailable() -> None:
    llm = OpenAICompatibleLLMClient(settings=Settings(LLM_API_KEY=""))
    with pytest.raises(ServiceUnavailableError):
        llm.generate_text("sys", "usr")


def test_resume_job_analysis_agent_behavior() -> None:
    fake_llm = FakeLLMClient()
    agent = ResumeJobAnalysisAgent(llm_client=fake_llm)

    profile = StructuredCandidateProfile(
        education=["B.S. in Computer Science"],
        experience=["Backend Engineer using Python, FastAPI, PostgreSQL, Docker"],
        projects=["CareerPilot: Built resume analyzer API using FastAPI."],
        skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
    )

    output = agent.analyze(
        profile=profile,
        job_description="Need Python, FastAPI, PostgreSQL, Kubernetes, Docker. Nice to have: Redis, GraphQL.",
        job_title="Backend Engineer",
    )

    assert fake_llm.calls == ["ExtractedJobRequirements", "QualitativeEvaluation"]
    assert "Python" in output.matching_skills
    assert "Kubernetes" in output.missing_skills
    assert len(output.relevant_projects) == 1
    assert len(output.strengths) == 2
    assert len(output.weaknesses) == 2
    # Required: 3/4 (75 * 0.55 = 41.25), Tech: 1/2 (50 * 0.25 = 12.5), Pref: 0/2 (0) => 53.8
    assert output.match_score == 53.8


def test_analysis_fastapi_endpoint_persists_match_and_enforces_auth(
    client: TestClient,
) -> None:
    # Unauthenticated blocked
    assert (
        client.post(
            "/api/v1/analysis/resume-job",
            json={
                "resume_id": "00000000-0000-0000-0000-000000000001",
                "job_id": "00000000-0000-0000-0000-000000000002",
            },
        ).status_code
        == 401
    )

    headers_a, _ = register_and_login(client, email="alice@example.com")
    headers_b, _ = register_and_login(client, email="bob@example.com")

    resume_resp = client.post(
        "/api/v1/resumes",
        headers=headers_a,
        json={
            "title": "Alice Backend Resume",
            "raw_text": (
                "Education\nB.S. Computer Science\n"
                "Skills\nPython, FastAPI, PostgreSQL, Docker\n"
                "Projects\nCareerPilot: Built resume analyzer API using FastAPI."
            ),
        },
    )
    resume_id = resume_resp.json()["id"]

    job_resp = client.post(
        "/api/v1/jobs",
        headers=headers_a,
        json={
            "title": "Senior Backend Engineer",
            "description": "Python, FastAPI, PostgreSQL, Kubernetes, Docker, AWS.",
        },
    )
    job_id = job_resp.json()["id"]

    # Override agent dependency with deterministic FakeLLMClient
    client.app.dependency_overrides[get_analysis_agent] = (
        lambda: ResumeJobAnalysisAgent(llm_client=FakeLLMClient())
    )
    try:
        # Cross-user access blocked
        forbidden = client.post(
            "/api/v1/analysis/resume-job",
            headers=headers_b,
            json={"resume_id": resume_id, "job_id": job_id},
        )
        assert forbidden.status_code == 403

        # Owner request succeeds and persists JobMatch + Job.extracted_requirements
        analyze_resp = client.post(
            "/api/v1/analysis/resume-job",
            headers=headers_a,
            json={"resume_id": resume_id, "job_id": job_id},
        )
        assert analyze_resp.status_code == 201, analyze_resp.text
        body = analyze_resp.json()
        match_id = body["job_match_id"]
        assert body["analysis"]["match_score"] == 53.8
        assert "Kubernetes" in body["analysis"]["missing_skills"]

        saved_match = client.get(
            f"/api/v1/job-matches/{match_id}", headers=headers_a
        )
        assert saved_match.status_code == 200
        assert saved_match.json()["status"] == "analyzed"
        assert saved_match.json()["match_score"] == 53.8

        saved_job = client.get(f"/api/v1/jobs/{job_id}", headers=headers_a)
        assert saved_job.status_code == 200
        assert "Python" in saved_job.json()["extracted_requirements"]["required_skills"]
    finally:
        client.app.dependency_overrides.pop(get_analysis_agent, None)
