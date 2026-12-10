"""Production hardening tests (rate limiting, security, token/cost tracking) and full E2E journey."""

import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.interview_prep_agent import InterviewPrepAgent
from app.agents.resume_job_analysis_agent import ResumeJobAnalysisAgent
from app.agents.resume_optimization_agent import ResumeOptimizationAgent
from app.api.routes.analysis import get_analysis_agent
from app.api.routes.interview_prep import get_interview_prep_agent
from app.api.routes.optimization import get_embedding_client, get_optimization_agent
from app.core.ai_usage import collect_ai_usage, estimate_cost_usd
from app.core.config import Settings, get_settings
from app.core.llm import OpenAICompatibleEmbeddingClient, OpenAICompatibleLLMClient
from app.core.logging import JsonFormatter
from app.main import create_app
from app.schemas.analysis import ExtractedJobRequirements
from tests.conftest import register_and_login
from tests.test_analysis_agent import FakeLLMClient as FakeAnalysisLLMClient
from tests.test_interview_prep_and_workflow import FakeInterviewPrepLLMClient
from tests.test_optimization_agent import (
    FakeEmbeddingClient,
    FakeOptimizationLLMClient,
)
from tests.test_resume_upload_and_parsing import _build_docx_bytes


def test_production_settings_validation() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY="short-insecure-key",
            CORS_ORIGINS=["https://app.careerpilot.example"],
        )

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY="a" * 40,
            CORS_ORIGINS=["*"],
        )

    valid = Settings(
        ENVIRONMENT="production",
        JWT_SECRET_KEY="x" * 40,
        CORS_ORIGINS=["https://careerpilot.example.com"],
        ENABLE_API_DOCS=False,
    )
    assert valid.ENVIRONMENT == "production"


def test_database_url_and_comma_cors_normalization(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass%401@db.host:5432/appdb")
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://app.vercel.app, https://careerpilot.onrender.com",
    )
    s1 = Settings()
    assert s1.DATABASE_URL == "postgresql+psycopg://user:pass%401@db.host:5432/appdb"
    assert s1.CORS_ORIGINS == [
        "https://app.vercel.app",
        "https://careerpilot.onrender.com",
    ]

    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.host:5432/appdb")
    monkeypatch.setenv("CORS_ORIGINS", '["https://json.example.com"]')
    s2 = Settings()
    assert s2.DATABASE_URL == "postgresql+psycopg://user:pass@db.host:5432/appdb"
    assert s2.CORS_ORIGINS == ["https://json.example.com"]


def test_json_log_formatter_and_security_headers(client: TestClient) -> None:
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Structured log check",
        args=(),
        exc_info=None,
    )
    record.request_id = "req-123"
    parsed = json.loads(formatter.format(record))
    assert parsed["request_id"] == "req-123"
    assert parsed["message"] == "Structured log check"

    resp = client.get("/health", headers={"X-Request-ID": "trace-abc-999"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "trace-abc-999"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"


def test_rate_limiting_middleware(monkeypatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_AI_REQUESTS_PER_MINUTE", "2")
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as rl_client:
        # 2 requests allowed, 3rd rejected with 429 + Retry-After
        r1 = rl_client.post("/api/v1/auth/login", json={"email": "a@b.com", "password": "x"})
        r2 = rl_client.post("/api/v1/auth/login", json={"email": "a@b.com", "password": "x"})
        r3 = rl_client.post("/api/v1/auth/login", json={"email": "a@b.com", "password": "x"})
        assert r1.status_code != 429
        assert r2.status_code != 429
        assert r3.status_code == 429
        assert r3.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert "Retry-After" in r3.headers

        # Health endpoint bypasses rate limiting
        assert rl_client.get("/health").status_code == 200

    get_settings.cache_clear()


def test_token_usage_and_cost_tracking(monkeypatch) -> None:
    cost = estimate_cost_usd("gpt-4o-mini", prompt_tokens=1_000_000, completion_tokens=1_000_000)
    assert cost == pytest.approx(0.75)

    settings = Settings(LLM_API_KEY="test-key", LLM_MODEL="gpt-4o-mini")
    llm = OpenAICompatibleLLMClient(settings=settings)
    emb = OpenAICompatibleEmbeddingClient(settings=settings)

    def _fake_post(url, headers=None, json=None):
        req = httpx.Request("POST", url)
        if url.endswith("/embeddings"):
            return httpx.Response(
                200,
                request=req,
                json={
                    "model": "text-embedding-3-small",
                    "data": [{"index": 0, "embedding": [0.1, 0.2]}],
                    "usage": {"prompt_tokens": 500, "total_tokens": 500},
                },
            )
        return httpx.Response(
            200,
            request=req,
            json={
                "model": "gpt-4o-mini",
                "choices": [
                    {
                        "message": {
                            "content": '{"required_skills":["Python"],"preferred_skills":[],"technologies":["FastAPI"],"experience_requirements":[],"education_requirements":[]}'
                        }
                    }
                ],
                "usage": {
                    "prompt_tokens": 1000,
                    "completion_tokens": 200,
                    "total_tokens": 1200,
                },
            },
        )

    class _FakeHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            return _fake_post(url, headers=headers, json=json)

    monkeypatch.setattr(httpx, "Client", _FakeHttpxClient)

    with collect_ai_usage() as events:
        parsed = llm.generate_structured("sys", "usr", ExtractedJobRequirements)
        vectors = emb.embed_texts(["Python backend"])

    assert parsed.required_skills == ["Python"]
    assert vectors == [[0.1, 0.2]]
    assert len(events) == 2
    assert events[0].total_tokens == 1200
    assert events[0].estimated_cost_usd > 0
    assert events[1].prompt_tokens == 500


def test_gemini_embedding_without_index_or_usage_and_key_alias(monkeypatch) -> None:
    s = Settings(LLM_API_KEY="", GEMINI_API_KEY="gemini-alias-key")
    assert s.LLM_API_KEY == "gemini-alias-key"

    emb = OpenAICompatibleEmbeddingClient(settings=s)

    class _GeminiEmbClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "object": "list",
                    "model": "models/gemini-embedding-001",
                    "data": [
                        {"object": "embedding", "embedding": [0.3, 0.4]},
                        {"object": "embedding", "embedding": [0.5, 0.6]},
                    ],
                },
            )

    monkeypatch.setattr(httpx, "Client", _GeminiEmbClient)
    with collect_ai_usage() as events:
        vectors = emb.embed_texts(["Python", "FastAPI"])

    assert vectors == [[0.3, 0.4], [0.5, 0.6]]
    assert len(events) == 1
    assert events[0].prompt_tokens > 0
    assert events[0].estimated_cost_usd > 0


def test_complete_user_to_interview_e2e_journey(client: TestClient) -> None:
    # 1. User Registration & Login
    headers, user = register_and_login(
        client, email="e2e.candidate@example.com", full_name="Alex Rivera"
    )
    assert user["email"] == "e2e.candidate@example.com"

    # 2. Resume Upload (DOCX) + Structured Profile Extraction
    docx_bytes = _build_docx_bytes(
        [
            "Software developer building web apps.",
            "Education",
            "B.S. in Computer Science",
            "Experience",
            "- Created a web application.",
            "- Built APIs with Python, FastAPI, and PostgreSQL.",
            "Projects",
            "- Built personal portfolio site.",
            "- CareerPilot: Built resume analyzer API using FastAPI.",
            "Skills",
            "Python, FastAPI, PostgreSQL, React, TypeScript, Docker",
        ]
    )
    up_resp = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        data={"title": "E2E Backend Resume"},
        files={
            "file": (
                "e2e_resume.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_resp.status_code == 201
    resume_id = up_resp.json()["id"]

    # 3. Job Description creation
    job_resp = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "title": "Senior Python Engineer",
            "company": "Acme Cloud",
            "description": "Python, FastAPI, PostgreSQL, Kubernetes, Docker, AWS. Preferred: Redis, GraphQL.",
        },
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]

    # 4. Match & Skill Gaps + 5. Resume Optimization + 6. Interview Questions
    client.app.dependency_overrides[get_analysis_agent] = (
        lambda: ResumeJobAnalysisAgent(llm_client=FakeAnalysisLLMClient())
    )
    client.app.dependency_overrides[get_embedding_client] = (
        lambda: FakeEmbeddingClient()
    )
    client.app.dependency_overrides[get_optimization_agent] = (
        lambda: ResumeOptimizationAgent(llm_client=FakeOptimizationLLMClient())
    )
    client.app.dependency_overrides[get_interview_prep_agent] = (
        lambda: InterviewPrepAgent(llm_client=FakeInterviewPrepLLMClient())
    )
    try:
        # Match + Skill Gaps
        match_resp = client.post(
            "/api/v1/analysis/resume-job",
            headers=headers,
            json={"resume_id": resume_id, "job_id": job_id},
        )
        assert match_resp.status_code == 201
        match_data = match_resp.json()
        assert match_data["analysis"]["match_score"] > 0
        assert "Kubernetes" in match_data["analysis"]["missing_skills"]

        # Resume Optimization + Evidence Validation
        opt_resp = client.post(
            "/api/v1/optimization/run",
            headers=headers,
            json={
                "resume_id": resume_id,
                "job_id": job_id,
                "job_match_id": match_data["job_match_id"],
            },
        )
        assert opt_resp.status_code == 201
        opt_id = opt_resp.json()["id"]

        # Accept verified changes & create Version 2
        accept_all = client.post(
            f"/api/v1/optimization/{opt_id}/accept-all",
            headers=headers,
            json={"apply_immediately": True, "version_label": "E2E Optimized v2"},
        )
        assert accept_all.status_code == 200
        assert accept_all.json()["version_number"] == 2
        v2_id = accept_all.json()["new_version_id"]

        # Generate Interview Questions using the optimized version
        prep_resp = client.post(
            "/api/v1/interview-prep/generate",
            headers=headers,
            json={
                "resume_id": resume_id,
                "resume_version_id": v2_id,
                "job_id": job_id,
                "job_match_id": match_data["job_match_id"],
                "questions_per_category": 1,
            },
        )
        assert prep_resp.status_code == 201
        prep = prep_resp.json()["prep_data"]
        assert len(prep["technical_questions"]) == 1
        assert len(prep["project_questions"]) == 1
        assert len(prep["behavioral_questions"]) == 1
        assert len(prep["missing_skill_questions"]) == 1

        # Usage summary endpoint accessible
        usage_resp = client.get("/api/v1/usage/summary", headers=headers)
        assert usage_resp.status_code == 200
        assert "total_estimated_cost_usd" in usage_resp.json()
    finally:
        for dep in (
            get_analysis_agent,
            get_embedding_client,
            get_optimization_agent,
            get_interview_prep_agent,
        ):
            client.app.dependency_overrides.pop(dep, None)
