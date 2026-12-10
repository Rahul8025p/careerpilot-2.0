"""Tests for Interview Preparation Agent, LangGraph supervisor workflow, retries, and logging."""

import logging
from typing import Type

from fastapi.testclient import TestClient

from app.agents.interview_prep_agent import InterviewPrepAgent
from app.agents.resume_job_analysis_agent import ResumeJobAnalysisAgent
from app.agents.resume_optimization_agent import ResumeOptimizationAgent
from app.api.routes.analysis import get_analysis_agent
from app.api.routes.interview_prep import get_interview_prep_agent
from app.api.routes.optimization import get_embedding_client, get_optimization_agent
from app.core.exceptions import ExternalServiceError
from app.schemas.interview_prep import InterviewPrepOutput, InterviewQuestionItem
from tests.conftest import register_and_login
from tests.test_analysis_agent import FakeLLMClient as FakeAnalysisLLMClient
from tests.test_optimization_agent import (
    FakeEmbeddingClient,
    FakeOptimizationLLMClient,
)


class FakeInterviewPrepLLMClient:
    """Deterministic fake LLM returning 4-category interview prep output."""

    def __init__(self, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.attempts = 0

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        return "ok"

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: Type,
    ):
        assert response_model is InterviewPrepOutput
        self.attempts += 1
        if self.attempts <= self.fail_times:
            raise ExternalServiceError("Transient LLM timeout during interview prep.")

        return InterviewPrepOutput(
            technical_questions=[
                InterviewQuestionItem(
                    question="How do you structure async dependencies and connection pooling in FastAPI with PostgreSQL?",
                    category="technical",
                    focus_area="FastAPI & PostgreSQL",
                    difficulty="medium",
                    why_asked="Validates production Python backend depth.",
                    key_points_to_cover=[
                        "Session lifecycle and dependency injection",
                        "Connection pool sizing and pool_pre_ping",
                    ],
                    preparation_tip="Walk through your FastAPI get_db pattern.",
                )
            ],
            project_questions=[
                InterviewQuestionItem(
                    question="In your CareerPilot project, how did you ensure resume optimizations stayed truthful?",
                    category="project",
                    focus_area="CareerPilot",
                    difficulty="hard",
                    why_asked="Probes system design and guardrail rigor.",
                    key_points_to_cover=[
                        "pgvector chunk retrieval",
                        "Deterministic evidence validation",
                    ],
                    preparation_tip="Reference concrete validation checks you implemented.",
                )
            ],
            behavioral_questions=[
                InterviewQuestionItem(
                    question="Tell me about a time you had to resolve a critical production bug under time pressure.",
                    category="behavioral",
                    focus_area="Ownership & Incident Response",
                    difficulty="medium",
                    why_asked="Assesses communication and debugging discipline.",
                    key_points_to_cover=["Situation", "Task", "Action", "Result"],
                    preparation_tip="Use the STAR framework with measurable impact.",
                )
            ],
            missing_skill_questions=[
                InterviewQuestionItem(
                    question="How would you deploy and scale a FastAPI service on Kubernetes?",
                    category="missing_skill",
                    focus_area="Kubernetes (Skill Gap)",
                    difficulty="medium",
                    why_asked="Probes readiness around the missing Kubernetes requirement.",
                    key_points_to_cover=[
                        "Deployments, Services, readiness/liveness probes",
                        "HorizontalPodAutoscaler basics",
                    ],
                    preparation_tip="Be transparent about Docker experience and explain how it maps to Kubernetes pods.",
                )
            ],
            overall_strategy="Lead with FastAPI/PostgreSQL strengths and address Kubernetes honestly via container fundamentals.",
        )


def _seed_resume_and_job(client: TestClient, headers: dict) -> tuple[str, str]:
    resume_resp = client.post(
        "/api/v1/resumes",
        headers=headers,
        json={
            "title": "Alice Backend Resume",
            "raw_text": (
                "Software developer building web apps.\n\n"
                "Experience\n"
                "- Created a web application.\n\n"
                "Projects\n"
                "- Built personal portfolio site.\n"
                "- CareerPilot: Built resume analyzer API using FastAPI.\n\n"
                "Skills\n"
                "Python, FastAPI, PostgreSQL, React, TypeScript, Docker"
            ),
        },
    )
    assert resume_resp.status_code == 201
    job_resp = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "title": "Senior Backend Engineer",
            "description": "Require Python, FastAPI, PostgreSQL, Kubernetes, Docker, AWS.",
        },
    )
    assert job_resp.status_code == 201
    return resume_resp.json()["id"], job_resp.json()["id"]


def test_interview_prep_endpoint_and_isolation(client: TestClient) -> None:
    headers_a, _ = register_and_login(client, email="alice@example.com")
    headers_b, _ = register_and_login(client, email="bob@example.com")
    resume_id, job_id = _seed_resume_and_job(client, headers_a)

    client.app.dependency_overrides[get_interview_prep_agent] = (
        lambda: InterviewPrepAgent(llm_client=FakeInterviewPrepLLMClient())
    )
    try:
        resp = client.post(
            "/api/v1/interview-prep/generate",
            headers=headers_a,
            json={"resume_id": resume_id, "job_id": job_id, "questions_per_category": 1},
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        session_id = body["id"]
        prep = body["prep_data"]
        assert len(prep["technical_questions"]) == 1
        assert len(prep["project_questions"]) == 1
        assert len(prep["behavioral_questions"]) == 1
        assert len(prep["missing_skill_questions"]) == 1

        # Cross-user access blocked
        assert (
            client.get(
                f"/api/v1/interview-prep/{session_id}", headers=headers_b
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/interview-prep/{session_id}", headers=headers_a
            ).status_code
            == 200
        )
    finally:
        client.app.dependency_overrides.pop(get_interview_prep_agent, None)


def test_langgraph_workflow_end_to_end_and_logging(
    client: TestClient, caplog
) -> None:
    caplog.set_level(logging.INFO)
    headers, _ = register_and_login(client, email="alice@example.com")
    resume_id, job_id = _seed_resume_and_job(client, headers)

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
        resp = client.post(
            "/api/v1/workflows/career-pilot/run",
            headers=headers,
            json={"resume_id": resume_id, "job_id": job_id},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()

        assert data["status"] == "completed"
        assert data["completed_steps"] == [
            "resume_job_analysis",
            "skill_gap_analysis",
            "resume_optimization",
            "interview_preparation",
        ]
        assert data["job_match_id"] is not None
        assert data["optimization_id"] is not None
        assert data["interview_prep_id"] is not None
        assert data["analysis"]["match_score"] > 0
        assert "Kubernetes" in data["skill_gaps"]["prioritized_gaps"]
        assert data["optimization_verified_changes"] == 2
        assert data["optimization_rejected_changes"] == 1
        assert len(data["interview_prep"]["missing_skill_questions"]) == 1

        log_text = caplog.text
        assert "agent=ResumeJobAnalysisAgent" in log_text
        assert "agent=ResumeOptimizationAgent" in log_text
        assert "agent=InterviewPrepAgent" in log_text
    finally:
        for dep in (
            get_analysis_agent,
            get_embedding_client,
            get_optimization_agent,
            get_interview_prep_agent,
        ):
            client.app.dependency_overrides.pop(dep, None)


def test_langgraph_supervisor_retries_and_recovers(client: TestClient) -> None:
    headers, _ = register_and_login(client, email="alice@example.com")
    resume_id, job_id = _seed_resume_and_job(client, headers)

    flaky_interview_llm = FakeInterviewPrepLLMClient(fail_times=1)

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
        lambda: InterviewPrepAgent(llm_client=flaky_interview_llm)
    )
    try:
        resp = client.post(
            "/api/v1/workflows/career-pilot/run",
            headers=headers,
            json={
                "resume_id": resume_id,
                "job_id": job_id,
                "max_retries_per_step": 1,
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == "completed"
        assert data["retry_counts"]["interview_preparation"] == 1
        assert any(
            entry["step"] == "interview_preparation" and entry["status"] == "retrying"
            for entry in data["execution_trace"]
        )
    finally:
        for dep in (
            get_analysis_agent,
            get_embedding_client,
            get_optimization_agent,
            get_interview_prep_agent,
        ):
            client.app.dependency_overrides.pop(dep, None)


def test_langgraph_supervisor_exhausted_retries_and_loop_guard(
    client: TestClient,
) -> None:
    headers, _ = register_and_login(client, email="alice@example.com")
    resume_id, job_id = _seed_resume_and_job(client, headers)

    always_failing_interview_llm = FakeInterviewPrepLLMClient(fail_times=5)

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
        lambda: InterviewPrepAgent(llm_client=always_failing_interview_llm)
    )
    try:
        # 1. Exhausted retries produces clean structured failure
        fail_resp = client.post(
            "/api/v1/workflows/career-pilot/run",
            headers=headers,
            json={
                "resume_id": resume_id,
                "job_id": job_id,
                "max_retries_per_step": 1,
            },
        )
        assert fail_resp.status_code == 200
        fail_data = fail_resp.json()
        assert fail_data["status"] == "failed"
        assert fail_data["retry_counts"]["interview_preparation"] == 1
        assert "Transient LLM timeout" in fail_data["error_message"]

        # 2. Tight max_steps stops workflow cleanly to prevent infinite loops
        loop_guard_resp = client.post(
            "/api/v1/workflows/career-pilot/run",
            headers=headers,
            json={
                "resume_id": resume_id,
                "job_id": job_id,
                "max_steps": 4,
                "max_retries_per_step": 2,
            },
        )
        # Note: CareerPilotWorkflowRequest enforces ge=4 on max_steps; 4 steps won't finish
        # all 4 pipeline stages when interview_preparation fails & retries, triggering max_steps=4!
        assert loop_guard_resp.status_code == 200
        loop_data = loop_guard_resp.json()
        assert loop_data["status"] == "failed"
        assert "max_steps=4" in loop_data["error_message"]
    finally:
        for dep in (
            get_analysis_agent,
            get_embedding_client,
            get_optimization_agent,
            get_interview_prep_agent,
        ):
            client.app.dependency_overrides.pop(dep, None)
