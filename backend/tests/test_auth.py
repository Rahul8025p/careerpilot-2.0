"""Tests for user registration, password hashing, JWT login, and data isolation."""

from fastapi.testclient import TestClient

from tests.conftest import register_and_login


def test_registration_and_duplicate_email(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Candidate@Example.com",
            "password": "MySecretPassword1!",
            "full_name": "Jordan Lee",
            "target_role": "ML Engineer",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "candidate@example.com"
    assert body["is_active"] is True
    assert "hashed_password" not in body
    assert "password" not in body

    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "candidate@example.com",
            "password": "AnotherPassword1!",
            "full_name": "Duplicate",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "CONFLICT"


def test_login_and_current_user(client: TestClient) -> None:
    headers, user = register_and_login(
        client, email="sam@example.com", password="CorrectPassword99!"
    )

    me_resp = client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == user["id"]

    # OAuth2 form endpoint (/token) also succeeds
    oauth_resp = client.post(
        "/api/v1/auth/token",
        data={"username": "sam@example.com", "password": "CorrectPassword99!"},
    )
    assert oauth_resp.status_code == 200
    assert oauth_resp.json()["token_type"] == "bearer"

    # Wrong password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "sam@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "UNAUTHORIZED"


def test_unauthorized_requests_blocked(client: TestClient) -> None:
    for method, path in [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/users"),
        ("GET", "/api/v1/resumes"),
        ("GET", "/api/v1/jobs"),
        ("GET", "/api/v1/job-matches"),
    ]:
        resp = client.request(method, path)
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "UNAUTHORIZED"

    bad_token_resp = client.get(
        "/api/v1/resumes",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert bad_token_resp.status_code == 401


def test_user_data_isolation(client: TestClient) -> None:
    headers_a, user_a = register_and_login(
        client, email="alice@example.com", full_name="Alice"
    )
    headers_b, user_b = register_and_login(
        client, email="bob@example.com", full_name="Bob"
    )

    # Alice creates a resume and a job
    resume_a = client.post(
        "/api/v1/resumes",
        headers=headers_a,
        json={"title": "Alice Resume", "raw_text": "Alice Python experience"},
    )
    assert resume_a.status_code == 201
    resume_a_id = resume_a.json()["id"]

    job_a = client.post(
        "/api/v1/jobs",
        headers=headers_a,
        json={"title": "Alice Target Job", "description": "Python role"},
    )
    assert job_a.status_code == 201
    job_a_id = job_a.json()["id"]

    # Bob's list endpoints must NOT return Alice's data
    assert client.get("/api/v1/resumes", headers=headers_b).json() == []
    assert client.get("/api/v1/jobs", headers=headers_b).json() == []
    assert [u["id"] for u in client.get("/api/v1/users", headers=headers_b).json()] == [
        user_b["id"]
    ]

    # Bob cannot fetch or mutate Alice's user, resume, or job
    assert (
        client.get(f"/api/v1/users/{user_a['id']}", headers=headers_b).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/resumes/{resume_a_id}", headers=headers_b).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/jobs/{job_a_id}", headers=headers_b).status_code
        == 403
    )
