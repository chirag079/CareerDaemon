"""Tests for resume text extraction and candidate resume uploads."""

from io import BytesIO

from docx import Document

from careerdemon.database.session import get_db
from careerdemon.main import app
from careerdemon.services.resumes import (
    MAX_RESUME_BYTES,
    ResumeParsingError,
    extract_resume_text,
)
from fastapi.testclient import TestClient
import pytest


def _docx_bytes() -> bytes:
    document = Document()
    document.add_heading("Candidate Resume", level=1)
    document.add_paragraph("Python, FastAPI, PostgreSQL and LangGraph")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Project"
    table.cell(0, 1).text = "Built an AI job search platform"
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_extract_resume_text_from_docx_includes_paragraphs_and_tables():
    text = extract_resume_text("resume.docx", _docx_bytes())

    assert "Python, FastAPI, PostgreSQL and LangGraph" in text
    assert "Built an AI job search platform" in text


@pytest.mark.parametrize(
    ("filename", "content", "message"),
    [
        ("resume.txt", b"plain text", "Only PDF and DOCX"),
        ("resume.docx", b"", "empty"),
        ("resume.pdf", b"not a pdf", "valid PDF or DOCX"),
        ("resume.docx", b"x" * (MAX_RESUME_BYTES + 1), "5 MB"),
    ],
)
def test_resume_extraction_rejects_invalid_files(filename, content, message):
    with pytest.raises(ResumeParsingError, match=message):
        extract_resume_text(filename, content)


def test_upload_resume_stores_extracted_text_on_candidate(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "Resume Upload Candidate"},
            )
            assert created.status_code == 201
            candidate_id = created.json()["id"]

            response = client.post(
                f"/api/v1/candidates/{candidate_id}/resume",
                files={
                    "file": (
                        "resume.docx",
                        _docx_bytes(),
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )

            assert response.status_code == 200
            assert "Python, FastAPI, PostgreSQL and LangGraph" in response.json()[
                "master_resume_text"
            ]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_upload_resume_rejects_unsupported_file_and_unknown_candidate(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "Resume Validation Candidate"},
            )
            candidate_id = created.json()["id"]

            unsupported = client.post(
                f"/api/v1/candidates/{candidate_id}/resume",
                files={"file": ("resume.txt", b"hello", "text/plain")},
            )
            assert unsupported.status_code == 422

            missing = client.post(
                "/api/v1/candidates/00000000-0000-0000-0000-000000000001/resume",
                files={"file": ("resume.docx", _docx_bytes(), "application/octet-stream")},
            )
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
