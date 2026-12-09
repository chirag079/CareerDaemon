"""Tests for structured AI resume analysis."""

import json

import pytest
from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app
from careerdemon.models.contracts import ModelResponse
from careerdemon.services.resume_analysis import (
    ResumeAnalysisError,
    _decode_json,
    analyze_resume,
)

VALID_ANALYSIS = {
    "summary": "Entry-level software engineer with Python experience.",
    "skills": [
        {
            "name": "Python",
            "proficiency_level": "Intermediate",
            "evidence": "Skills: Python, FastAPI",
        }
    ],
    "experience": [],
    "education": [
        {
            "institution": "Example University",
            "qualification": "B.Tech",
            "field_of_study": "Information Technology",
            "graduation_date": "2026",
            "evidence": "B.Tech in Information Technology, 2026",
        }
    ],
    "projects": [],
    "certifications": [],
    "achievements": [],
    "missing_or_unclear": ["Employment dates are not stated."],
}


class FakeModelService:
    def __init__(self, content):
        self.content = content
        self.request = None

    async def generate(self, request):
        self.request = request
        return ModelResponse(
            content=self.content,
            provider="fake",
            model="test-model",
        )


@pytest.mark.asyncio
async def test_analyze_resume_returns_validated_data_and_model_provenance():
    service = FakeModelService(json.dumps(VALID_ANALYSIS))

    source_text = "Skills: Python, FastAPI\nB.Tech in Information Technology, 2026"
    analysis, provider, model = await analyze_resume(service, source_text)

    assert analysis.skills[0].name == "Python"
    assert analysis.education[0].qualification == "B.Tech"
    assert provider == "fake"
    assert model == "test-model"
    assert service.request.temperature == 0



@pytest.mark.asyncio
async def test_analyze_resume_accepts_evidence_with_whitespace_differences():
    service = FakeModelService(json.dumps(VALID_ANALYSIS))
    source_text = "Skills:   Python, FastAPI\n\nB.Tech in Information Technology, 2026"

    analysis, _, _ = await analyze_resume(service, source_text)

    assert analysis.skills[0].evidence == "Skills: Python, FastAPI"


@pytest.mark.asyncio
async def test_analyze_resume_rejects_fabricated_evidence():
    invalid_analysis = json.loads(json.dumps(VALID_ANALYSIS))
    invalid_analysis["education"][0]["evidence"] = "Graduated top of the class in 2026"
    service = FakeModelService(json.dumps(invalid_analysis))

    with pytest.raises(ResumeAnalysisError, match="education item 1"):
        await analyze_resume(
            service,
            "Skills: Python, FastAPI\nB.Tech in Information Technology, 2026",
        )


@pytest.mark.asyncio
async def test_analyze_resume_rejects_evidence_from_another_resume_section():
    invalid_analysis = json.loads(json.dumps(VALID_ANALYSIS))
    invalid_analysis["skills"][0]["evidence"] = "B.Tech in Information Technology, 2026"
    service = FakeModelService(json.dumps(invalid_analysis))

    with pytest.raises(ResumeAnalysisError, match="skills item 1"):
        await analyze_resume(
            service,
            "Skills: Python, FastAPI\nB.Tech in Information Technology, 2026",
        )


def test_decode_json_accepts_markdown_fences():
    fence = chr(96) * 3
    decoded = _decode_json(fence + "json" + chr(10) + '{"skills": []}' + chr(10) + fence)

    assert decoded == {"skills": []}


@pytest.mark.asyncio
async def test_analyze_resume_rejects_invalid_json():
    service = FakeModelService("not json")

    with pytest.raises(ResumeAnalysisError, match="invalid JSON"):
        await analyze_resume(service, "Skills: Python")


@pytest.mark.asyncio
async def test_analyze_resume_rejects_schema_invalid_json():
    service = FakeModelService('{"skills": [{"name": "Python"}]}')

    with pytest.raises(ResumeAnalysisError, match="schema"):
        await analyze_resume(service, "Skills: Python")


def test_resume_analysis_endpoint_returns_draft_without_mutating_profile(
    db_session, monkeypatch
):
    def override_get_db():
        yield db_session

    fake_service = FakeModelService(json.dumps(VALID_ANALYSIS))
    monkeypatch.setattr(
        "careerdemon.main.get_model_runtime",
        lambda: (fake_service, None, {}),
    )
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "Resume Analysis Candidate"},
            )
            candidate_id = created.json()["id"]
            uploaded = client.patch(
                f"/api/v1/candidates/{candidate_id}",
                json={
                    "master_resume_text": (
                        "Skills: Python, FastAPI\n"
                        "B.Tech in Information Technology, 2026"
                    )
                },
            )
            assert uploaded.status_code == 200

            response = client.post(
                f"/api/v1/candidates/{candidate_id}/resume/analyze"
            )
            assert response.status_code == 200
            body = response.json()
            assert body["analysis"]["skills"][0]["name"] == "Python"
            assert body["provider"] == "fake"

            profile = client.get(f"/api/v1/candidates/{candidate_id}")
            assert profile.status_code == 200
            assert profile.json()["skills"] == []
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_resume_analysis_requires_uploaded_resume(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "No Resume Candidate"},
            )
            response = client.post(
                f"/api/v1/candidates/{created.json()['id']}/resume/analyze"
            )
            assert response.status_code == 409
    finally:
        app.dependency_overrides.pop(get_db, None)
