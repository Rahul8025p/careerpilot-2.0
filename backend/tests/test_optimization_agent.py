"""Tests for pgvector RAG indexing/retrieval, evidence validation, Optimization Agent, and approval."""

from typing import List, Type

from fastapi.testclient import TestClient

from app.agents.evidence_validator import validate_proposed_change
from app.agents.resume_optimization_agent import ResumeOptimizationAgent
from app.api.routes.optimization import get_embedding_client, get_optimization_agent
from app.schemas.optimization import (
    OptimizationProposalLLM,
    ProposedChangeLLM,
    RetrievedEvidence,
)
from app.schemas.resume import StructuredCandidateProfile
from app.services import rag_service
from tests.conftest import register_and_login


class FakeEmbeddingClient:
    """Deterministic keyword-projection embedding generator for semantic similarity tests."""

    _VOCAB = [
        "react",
        "python",
        "fastapi",
        "postgresql",
        "docker",
        "kubernetes",
        "web",
        "api",
        "frontend",
        "backend",
    ]

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        vectors: List[List[float]] = []
        for text in texts:
            lower = text.lower()
            vec = [1.0 if term in lower else 0.0 for term in self._VOCAB]
            # Pad to fixed size 16 so vectors are non-zero and consistent
            vec.extend([0.05] * (16 - len(vec)))
            vectors.append(vec)
        return vectors


class FakeOptimizationLLMClient:
    """Test double returning mixed verified + hallucinated proposals to test guardrails."""

    def generate_text(self, system_prompt: str, user_prompt: str) -> str:
        return "ok"

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: Type,
    ):
        assert response_model is OptimizationProposalLLM
        return OptimizationProposalLLM(
            summary="Proposed tailored summary and bullet improvements grounded in resume.",
            reordered_skills=["React", "TypeScript", "Python", "Kubernetes"],
            changes=[
                ProposedChangeLLM(
                    category="experience_bullet",
                    target_section="experience",
                    original_text="Created a web application.",
                    proposed_text=(
                        "Developed a React-based web application backed by Python and FastAPI."
                    ),
                    supporting_evidence="Created a web application.",
                    evidence_chunk_ids=[],
                    rationale="Highlights verified React and FastAPI stack from resume.",
                ),
                ProposedChangeLLM(
                    category="project_bullet",
                    target_section="projects",
                    original_text="Built personal portfolio site.",
                    proposed_text=(
                        "Built personal portfolio site deployed on Kubernetes with Terraform."
                    ),
                    supporting_evidence="Built personal portfolio site.",
                    evidence_chunk_ids=[],
                    rationale="Attempts to insert unverified JD keywords.",
                ),
                ProposedChangeLLM(
                    category="professional_summary",
                    target_section="summary",
                    original_text="Software developer building web apps.",
                    proposed_text=(
                        "Full-stack software developer specializing in React and FastAPI web applications."
                    ),
                    supporting_evidence="Software developer building web apps.",
                    evidence_chunk_ids=[],
                    rationale="Aligns summary with target role using verified skills.",
                ),
            ],
        )


def test_evidence_validator_react_example_and_metric_guardrail() -> None:
    profile_without_react = StructuredCandidateProfile(
        experience=["Created a web application."],
        skills=["Python", "HTML", "CSS"],
    )
    profile_with_react = StructuredCandidateProfile(
        experience=["Created a web application."],
        skills=["Python", "React", "HTML", "CSS"],
    )

    react_change = ProposedChangeLLM(
        category="experience_bullet",
        target_section="experience",
        original_text="Created a web application.",
        proposed_text="Developed a React-based web application for internal users.",
        supporting_evidence="Created a web application.",
        rationale="Align with React requirement.",
    )

    # Reject when React is NOT in resume
    rejected = validate_proposed_change(
        react_change,
        raw_text="Created a web application.\nSkills: Python, HTML, CSS",
        profile=profile_without_react,
        retrieved_chunks=[],
        jd_terms=["React"],
    )
    assert rejected.validation_status == "rejected_unsupported"
    assert "react" in rejected.validation_notes.lower()

    # Verify when React IS in resume
    verified = validate_proposed_change(
        react_change,
        raw_text="Created a web application.\nSkills: Python, React, HTML, CSS",
        profile=profile_with_react,
        retrieved_chunks=[],
        jd_terms=["React"],
    )
    assert verified.validation_status == "verified"

    # Reject fabricated numeric metric (e.g. "45%")
    metric_change = ProposedChangeLLM(
        category="experience_bullet",
        target_section="experience",
        original_text="Created a web application.",
        proposed_text="Developed a React-based web application reducing latency by 45%.",
        supporting_evidence="Created a web application.",
        rationale="Add impact metric.",
    )
    metric_rejected = validate_proposed_change(
        metric_change,
        raw_text="Created a web application.\nSkills: Python, React",
        profile=profile_with_react,
        retrieved_chunks=[],
    )
    assert metric_rejected.validation_status == "rejected_unsupported"
    assert "45%" in metric_rejected.validation_notes


def test_chunking_and_semantic_retrieval() -> None:
    raw_text = (
        "Summary\nBackend engineer building APIs.\n\n"
        "Experience\n- Created a web application using Python and FastAPI.\n"
        "- Managed PostgreSQL schema migrations.\n\n"
        "Projects\n- React Dashboard: Built frontend charts.\n\n"
        "Skills\nPython, FastAPI, React, PostgreSQL"
    )
    chunks = rag_service.chunk_resume(raw_text)
    sections = [sec for sec, _ in chunks]
    assert "summary" in sections
    assert "experience" in sections
    assert "projects" in sections
    assert "skills" in sections
    assert len(chunks) >= 5


def test_full_rag_optimization_validation_and_human_approval_flow(
    client: TestClient,
) -> None:
    headers_a, _ = register_and_login(client, email="alice@example.com")
    headers_b, _ = register_and_login(client, email="bob@example.com")

    resume_resp = client.post(
        "/api/v1/resumes",
        headers=headers_a,
        json={
            "title": "Alice Fullstack Resume",
            "raw_text": (
                "Software developer building web apps.\n\n"
                "Experience\n"
                "- Created a web application.\n\n"
                "Projects\n"
                "- Built personal portfolio site.\n\n"
                "Skills\n"
                "Python, FastAPI, React, TypeScript"
            ),
        },
    )
    assert resume_resp.status_code == 201
    resume_id = resume_resp.json()["id"]

    job_resp = client.post(
        "/api/v1/jobs",
        headers=headers_a,
        json={
            "title": "Fullstack React + FastAPI Engineer",
            "description": "Need React, TypeScript, Python, FastAPI, Kubernetes, and Terraform.",
        },
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]

    client.app.dependency_overrides[get_embedding_client] = lambda: FakeEmbeddingClient()
    client.app.dependency_overrides[get_optimization_agent] = (
        lambda: ResumeOptimizationAgent(llm_client=FakeOptimizationLLMClient())
    )
    try:
        # 1. Explicit RAG indexing endpoint
        index_resp = client.post(
            f"/api/v1/resumes/{resume_id}/index",
            headers=headers_a,
        )
        assert index_resp.status_code == 200, index_resp.text
        assert index_resp.json()["chunks_indexed"] >= 4

        # 2. Run Optimization Agent
        opt_resp = client.post(
            "/api/v1/optimization/run",
            headers=headers_a,
            json={"resume_id": resume_id, "job_id": job_id, "top_k_evidence": 4},
        )
        assert opt_resp.status_code == 201, opt_resp.text
        opt_data = opt_resp.json()
        opt_id = opt_data["id"]

        # Unverified skill "Kubernetes" stripped from reordered_skills
        assert "Kubernetes" not in opt_data["reordered_skills"]
        assert set(opt_data["reordered_skills"]) == {"React", "TypeScript", "Python"}
        assert len(opt_data["retrieved_evidence"]) > 0

        changes = opt_data["changes"]
        assert len(changes) == 3

        exp_change = next(c for c in changes if c["category"] == "experience_bullet")
        proj_change = next(c for c in changes if c["category"] == "project_bullet")
        sum_change = next(c for c in changes if c["category"] == "professional_summary")

        assert exp_change["validation_status"] == "verified"
        assert sum_change["validation_status"] == "verified"
        # Hallucinated Kubernetes + Terraform rejected by EvidenceValidator
        assert proj_change["validation_status"] == "rejected_unsupported"

        # 3. Cross-user isolation
        assert (
            client.get(
                f"/api/v1/optimization/{opt_id}", headers=headers_b
            ).status_code
            == 403
        )

        # 4. Cannot accept an unsupported/rejected change
        bad_accept = client.post(
            f"/api/v1/optimization/{opt_id}/changes/{proj_change['id']}/accept",
            headers=headers_a,
        )
        assert bad_accept.status_code == 400

        # 5. Individual accept & reject
        acc_resp = client.post(
            f"/api/v1/optimization/{opt_id}/changes/{exp_change['id']}/accept",
            headers=headers_a,
        )
        assert acc_resp.status_code == 200
        assert acc_resp.json()["approval_status"] == "accepted"

        rej_resp = client.post(
            f"/api/v1/optimization/{opt_id}/changes/{sum_change['id']}/reject",
            headers=headers_a,
        )
        assert rej_resp.status_code == 200
        assert rej_resp.json()["approval_status"] == "rejected"

        # 6. Apply accepted changes -> creates Version 2
        apply_resp = client.post(
            f"/api/v1/optimization/{opt_id}/apply",
            headers=headers_a,
        )
        assert apply_resp.status_code == 201, apply_resp.text
        applied = apply_resp.json()
        assert applied["version_number"] == 2
        assert applied["applied_change_count"] == 1
        assert "Developed a React-based web application" in applied["content_text"]
        assert "Kubernetes" not in applied["content_text"]

        versions_resp = client.get(
            f"/api/v1/resumes/{resume_id}/versions", headers=headers_a
        )
        assert len(versions_resp.json()) == 2
        assert versions_resp.json()[1]["source"] == "ai_optimized"

        # 7. Accept-all workflow (applies all verified changes, skips rejected ones, creates Version 3)
        opt_resp_2 = client.post(
            "/api/v1/optimization/run",
            headers=headers_a,
            json={"resume_id": resume_id, "job_id": job_id},
        )
        opt_id_2 = opt_resp_2.json()["id"]

        accept_all_resp = client.post(
            f"/api/v1/optimization/{opt_id_2}/accept-all",
            headers=headers_a,
            json={"apply_immediately": True, "version_label": "Accepted All v3"},
        )
        assert accept_all_resp.status_code == 200, accept_all_resp.text
        all_applied = accept_all_resp.json()
        assert all_applied["version_number"] == 3
        assert all_applied["applied_change_count"] == 2
        assert all_applied["label"] == "Accepted All v3"
    finally:
        client.app.dependency_overrides.pop(get_embedding_client, None)
        client.app.dependency_overrides.pop(get_optimization_agent, None)
