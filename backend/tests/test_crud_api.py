"""Integration tests for protected CRUD endpoints."""

import uuid

from fastapi.testclient import TestClient

from tests.conftest import register_and_login


def test_health_and_openapi(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/resumes/upload" in paths
    assert "/api/v1/jobs" in paths
    assert "/api/v1/job-matches" in paths

    assert client.get("/docs").status_code == 200


def test_full_crud_lifecycle(client: TestClient) -> None:
    headers, user = register_and_login(client)
    user_id = user["id"]

    # Update profile
    patch_user = client.patch(
        f"/api/v1/users/{user_id}",
        headers=headers,
        json={"target_role": "Staff Backend Engineer"},
    )
    assert patch_user.status_code == 200
    assert patch_user.json()["target_role"] == "Staff Backend Engineer"

    # Create Resume (auto-seeds Version 1)
    resume_resp = client.post(
        "/api/v1/resumes",
        headers=headers,
        json={
            "title": "Python Backend Resume",
            "file_type": "text",
            "raw_text": "Skills\nPython, FastAPI, PostgreSQL\nExperience\nBuilt FastAPI services.",
        },
    )
    assert resume_resp.status_code == 201
    resume_id = resume_resp.json()["id"]
    assert resume_resp.json()["parsed_data"]["skills"] == [
        "Python",
        "FastAPI",
        "PostgreSQL",
    ]

    versions_resp = client.get(
        f"/api/v1/resumes/{resume_id}/versions", headers=headers
    )
    assert versions_resp.status_code == 200
    versions = versions_resp.json()
    assert len(versions) == 1
    assert versions[0]["version_number"] == 1
    v1_id = versions[0]["id"]

    # Create Version 2
    v2_resp = client.post(
        f"/api/v1/resumes/{resume_id}/versions",
        headers=headers,
        json={
            "label": "Tailored v2",
            "content_text": "Scaled FastAPI + PostgreSQL APIs by 40%.",
            "source": "manual",
        },
    )
    assert v2_resp.status_code == 201
    assert v2_resp.json()["version_number"] == 2
    v2_id = v2_resp.json()["id"]

    # Create Job
    job_resp = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "title": "Senior Python Engineer",
            "company": "Acme Cloud",
            "description": "Looking for FastAPI, PostgreSQL, and Docker experience.",
        },
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]

    # Create JobMatch
    match_resp = client.post(
        "/api/v1/job-matches",
        headers=headers,
        json={
            "resume_id": resume_id,
            "resume_version_id": v2_id,
            "job_id": job_id,
            "match_score": 85.0,
            "status": "analyzed",
            "matched_skills": ["FastAPI", "PostgreSQL"],
            "missing_skills": ["Docker"],
            "analysis_summary": "Strong backend alignment; missing Docker.",
        },
    )
    assert match_resp.status_code == 201
    match_id = match_resp.json()["id"]

    patch_match = client.patch(
        f"/api/v1/job-matches/{match_id}",
        headers=headers,
        json={"match_score": 90.0, "resume_version_id": v1_id},
    )
    assert patch_match.status_code == 200
    assert patch_match.json()["match_score"] == 90.0

    del_match = client.delete(f"/api/v1/job-matches/{match_id}", headers=headers)
    assert del_match.status_code == 204
    assert (
        client.get(f"/api/v1/job-matches/{match_id}", headers=headers).status_code
        == 404
    )


def test_validation_and_not_found_errors(client: TestClient) -> None:
    headers, _ = register_and_login(client)
    missing_id = str(uuid.uuid4())
    resp = client.get(f"/api/v1/resumes/{missing_id}", headers=headers)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"

    bad_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "short", "full_name": ""},
    )
    assert bad_reg.status_code == 422
    assert bad_reg.json()["error"]["code"] == "VALIDATION_ERROR"
