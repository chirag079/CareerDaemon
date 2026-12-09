"""Tests for source-grounded job-specific resume tailoring."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from careerdemon.models.contracts import ModelResponse
from careerdemon.services.resume_tailoring import (
    ResumeTailoringError,
    tailor_resume,
)


class FakeModelService:
    def __init__(self, content: str):
        self.content = content

    async def generate(self, request):
        return ModelResponse(content=self.content, provider="fake", model="test-model")


def _candidate():
    return SimpleNamespace(
        id=uuid4(),
        headline="Applied AI Engineer",
        profile_summary="Built a RAG assistant using Python and FastAPI.",
        skills=[
            SimpleNamespace(
                skill=SimpleNamespace(name="Python"),
                proficiency_level="Intermediate",
                years_experience=None,
            )
        ],
        experience=[
            {
                "company": "Example",
                "title": "AI Intern",
                "responsibilities": ["Processed 600k+ product records."],
                "evidence": "Processed 600k+ product records.",
            }
        ],
        education=[],
        projects=[],
        master_resume_text=None,
    )


def _job():
    return SimpleNamespace(
        id=uuid4(),
        title="Applied AI Engineer",
        description_text="Requirements: Python, retrieval augmented generation.",
    )


def _response(bullet: str, evidence: str):
    return json.dumps(
        {
            "headline": "Applied AI Engineer",
            "summary": "Python engineer with RAG experience.",
            "skills_to_highlight": ["Python"],
            "experience_bullets": [
                {
                    "section": "Experience",
                    "text": bullet,
                    "source_evidence": evidence,
                }
            ],
            "project_bullets": [],
            "missing_evidence": ["RAG retrieval benchmark scores and evaluation dataset."],
            "keyword_gaps": [],
            "estimated_word_count": 20,
        }
    )


@pytest.mark.asyncio
async def test_tailoring_returns_unpersisted_evidence_grounded_draft():
    candidate = _candidate()
    job = _job()
    service = FakeModelService(
        _response(
            "Processed 600k+ product records.",
            "Processed 600k+ product records.",
        )
    )

    draft = await tailor_resume(service, candidate, job)

    assert draft.candidate_id == candidate.id
    assert draft.job_id == job.id
    assert draft.experience_bullets[0].text == "Processed 600k+ product records."
    assert draft.requires_human_approval is True
    assert "RAG retrieval benchmark" in draft.missing_evidence[0]


@pytest.mark.asyncio
async def test_tailoring_rejects_numeric_claim_not_in_source_evidence():
    service = FakeModelService(
        _response(
            "Processed 900k+ product records.",
            "Processed 600k+ product records.",
        )
    )

    with pytest.raises(ResumeTailoringError, match="numeric claim"):
        await tailor_resume(service, _candidate(), _job())


@pytest.mark.asyncio
async def test_tailoring_rejects_unverifiable_source_evidence():
    service = FakeModelService(
        _response(
            "Improved retrieval precision by 40%.",
            "Improved retrieval precision by 40%.",
        )
    )

    with pytest.raises(ResumeTailoringError, match="source evidence"):
        await tailor_resume(service, _candidate(), _job())


@pytest.mark.asyncio
async def test_tailoring_requires_job_description():
    job = _job()
    job.description_text = None

    with pytest.raises(ResumeTailoringError, match="no description"):
        await tailor_resume(FakeModelService("{}"), _candidate(), job)



@pytest.mark.asyncio
async def test_tailoring_rejects_numeric_claim_in_summary():
    payload = json.loads(
        _response("Processed 600k+ product records.", "Processed 600k+ product records.")
    )
    payload["summary"] = "Processed 1.2 million records with Python."
    service = FakeModelService(json.dumps(payload))

    with pytest.raises(ResumeTailoringError, match="headline, summary, or skills"):
        await tailor_resume(service, _candidate(), _job())


@pytest.mark.asyncio
async def test_tailoring_rejects_skill_not_in_approved_skill_list():
    payload = json.loads(
        _response("Processed 600k+ product records.", "Processed 600k+ product records.")
    )
    payload["skills_to_highlight"] = ["Python", "Kubernetes"]
    service = FakeModelService(json.dumps(payload))

    with pytest.raises(ResumeTailoringError, match="skills not present"):
        await tailor_resume(service, _candidate(), _job())
