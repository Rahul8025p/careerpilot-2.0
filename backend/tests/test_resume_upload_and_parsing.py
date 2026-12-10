"""Tests for resume file validation, text extraction, metadata, and structured parsing."""

import io
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import register_and_login

SAMPLE_RESUME_LINES = [
    "Alex Rivera",
    "alex@example.com",
    "Summary",
    "Backend engineer specializing in distributed APIs.",
    "Education",
    "B.S. in Computer Science, State University (2018 - 2022)",
    "Experience",
    "- Senior Backend Engineer at Acme Cloud (2023 - Present): Built FastAPI microservices.",
    "- Software Engineer at Beta Systems (2022 - 2023): Maintained PostgreSQL pipelines.",
    "Projects",
    "- CareerPilot: Built resume analyzer and job matching platform.",
    "Skills",
    "Languages: Python, SQL, TypeScript",
    "Frameworks & Infra: FastAPI, PostgreSQL, Docker | Kubernetes",
    "Achievements",
    "- Winner of Acme Cloud Annual Hackathon 2024",
    "Certifications",
    "- AWS Certified Solutions Architect - Associate",
]


def _build_docx_bytes(lines: list[str]) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_pdf_bytes(lines: list[str]) -> bytes:
    """Construct a valid minimal 1-page PDF containing the given lines."""
    escaped_ops = ["BT", "/F1 11 Tf", "50 760 Td", "14 TL"]
    for idx, line in enumerate(lines):
        safe = (
            line.replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
        )
        if idx == 0:
            escaped_ops.append(f"({safe}) Tj")
        else:
            escaped_ops.append(f"T* ({safe}) Tj")
    escaped_ops.append("ET")
    stream_data = "\n".join(escaped_ops).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        (
            b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
        ),
        (
            f"5 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream\nendobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(pdf)


def test_file_validation_rejections(client: TestClient, monkeypatch) -> None:
    headers, _ = register_and_login(client)

    # 1. Unsupported extension
    bad_ext = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("resume.txt", b"plain text", "text/plain")},
    )
    assert bad_ext.status_code == 415
    assert bad_ext.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # 2. Fake PDF magic bytes
    fake_pdf = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert fake_pdf.status_code == 415
    assert fake_pdf.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # 3. Empty file
    empty_pdf = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_pdf.status_code == 400
    assert empty_pdf.json()["error"]["code"] == "BAD_REQUEST"

    # 4. File size exceeds limit
    monkeypatch.setenv("MAX_RESUME_FILE_SIZE_BYTES", "100")
    get_settings.cache_clear()
    too_big = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={
            "file": (
                "big.pdf",
                b"%PDF-1.4 " + (b"x" * 200),
                "application/pdf",
            )
        },
    )
    assert too_big.status_code == 413
    assert too_big.json()["error"]["code"] == "FILE_TOO_LARGE"
    get_settings.cache_clear()


def test_upload_and_parse_docx_resume(client: TestClient) -> None:
    headers, _ = register_and_login(client)
    docx_bytes = _build_docx_bytes(SAMPLE_RESUME_LINES)

    resp = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        data={"title": "Alex DOCX Resume"},
        files={
            "file": (
                "alex_resume.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()

    # Original resume metadata stored
    assert data["title"] == "Alex DOCX Resume"
    assert data["original_filename"] == "alex_resume.docx"
    assert data["file_type"] == "docx"
    assert data["file_size_bytes"] == len(docx_bytes)
    assert len(data["checksum_sha256"]) == 64
    assert Path(data["storage_path"]).exists()

    # Structured candidate profile populated
    profile = data["parsed_data"]
    assert any("Computer Science" in item for item in profile["education"])
    assert len(profile["experience"]) == 2
    assert any("CareerPilot" in item for item in profile["projects"])
    assert set(profile["skills"]) >= {
        "Python",
        "SQL",
        "TypeScript",
        "FastAPI",
        "PostgreSQL",
        "Docker",
        "Kubernetes",
    }
    assert any("Hackathon" in item for item in profile["achievements"])
    assert any("AWS" in item for item in profile["certifications"])

    # Dedicated profile endpoint returns identical structure
    profile_resp = client.get(
        f"/api/v1/resumes/{data['id']}/profile", headers=headers
    )
    assert profile_resp.status_code == 200
    assert profile_resp.json() == profile


def test_upload_and_parse_pdf_resume(client: TestClient) -> None:
    headers, _ = register_and_login(client)
    pdf_bytes = _build_pdf_bytes(SAMPLE_RESUME_LINES)

    resp = client.post(
        "/api/v1/resumes/upload",
        headers=headers,
        files={"file": ("alex_resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()

    assert data["file_type"] == "pdf"
    assert data["original_filename"] == "alex_resume.pdf"
    assert data["file_size_bytes"] == len(pdf_bytes)
    assert "FastAPI" in data["raw_text"]

    profile = data["parsed_data"]
    assert len(profile["education"]) >= 1
    assert len(profile["experience"]) >= 2
    assert len(profile["projects"]) >= 1
    assert "Python" in profile["skills"]
    assert "FastAPI" in profile["skills"]
    assert len(profile["achievements"]) >= 1
    assert len(profile["certifications"]) >= 1
