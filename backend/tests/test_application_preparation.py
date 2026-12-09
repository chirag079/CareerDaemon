"""Tests for evidence-grounded application answers and recruiter outreach."""

import json
from uuid import uuid4

import pytest

FACT = "Built Python APIs for student projects."


class FakeModelService:
    def __init__(self, payload):
        self.payload = payload
        self.request = None

    async def generate(self, request):
        self.request = request
        return type(
            "FakeResponse",
            (),
            {
                "content": json.dumps(self.payload),
                "provider": "test-provider",
                "model": "test-model",
            },
        )()


@pytest.fixture
def candidate():
    return type(
        "Candidate",
        (),
        {
            "id": uuid4(),
            "headline": None,
            "profile_summary": FACT,
            "skills": [],
            "experience": [],
            "education": [],
            "projects": [],
            "master_resume_text": None,
        },
    )()


@pytest.fixture
def job():
    company = type("Company", (), {"name": "Example Labs"})()
    return type(
        "Job",
        (),
        {
            "id": uuid4(),
            "title": "Applied AI Engineer",
            "description_text": "Build Python services and APIs.",
            "company": company,
        },
    )()


@pytest.mark.asyncio
async def test_application_answer_uses_profile_evidence_and_requires_review(candidate, job):
    from careerdemon.schemas.application_preparation import ApplicationAnswerRequest
    from careerdemon.services.application_preparation import generate_application_answer
    model = FakeModelService(
        {
            "answer": "I have built Python APIs for student projects.",
            "source_evidence": [FACT],
            "missing_evidence": [],
        }
    )
    draft = await generate_application_answer(
        model,
        candidate,
        job,
        ApplicationAnswerRequest(question="Describe your relevant experience."),
    )
    assert draft.source_evidence == [FACT]
    assert draft.requires_human_approval is True
    assert "untrusted" in model.request.system_prompt.lower()


@pytest.mark.asyncio
async def test_application_answer_rejects_unverified_evidence(candidate, job):
    from careerdemon.schemas.application_preparation import ApplicationAnswerRequest
    from careerdemon.services.application_preparation import (
        ApplicationPreparationError,
        generate_application_answer,
    )
    model = FakeModelService(
        {
            "answer": "I led a team of 12 engineers.",
            "source_evidence": ["Led a team of 12 engineers."],
            "missing_evidence": [],
        }
    )
    with pytest.raises(ApplicationPreparationError, match="not found"):
        await generate_application_answer(
            model,
            candidate,
            job,
            ApplicationAnswerRequest(question="Describe your leadership experience."),
        )


@pytest.mark.asyncio
async def test_linkedin_recruiter_message_has_no_subject_and_requires_evidence(candidate, job):
    from careerdemon.schemas.application_preparation import RecruiterMessageRequest
    from careerdemon.services.application_preparation import generate_recruiter_message
    model = FakeModelService(
        {
            "subject": None,
            "message": (
                "Hello, I have built Python APIs for student projects "
                "and am interested in this role."
            ),
            "source_evidence": [FACT],
        }
    )
    draft = await generate_recruiter_message(
        model, candidate, job, RecruiterMessageRequest(channel="linkedin")
    )
    assert draft.channel == "linkedin"
    assert draft.subject is None
    assert draft.requires_human_approval is True


@pytest.mark.asyncio
async def test_email_recruiter_message_requires_subject(candidate, job):
    from careerdemon.schemas.application_preparation import RecruiterMessageRequest
    from careerdemon.services.application_preparation import (
        ApplicationPreparationError,
        generate_recruiter_message,
    )
    model = FakeModelService(
        {
            "subject": None,
            "message": "I am interested in the role.",
            "source_evidence": [FACT],
        }
    )
    with pytest.raises(ApplicationPreparationError, match="subject"):
        await generate_recruiter_message(
            model, candidate, job, RecruiterMessageRequest(channel="email")
        )
