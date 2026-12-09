"""Tests for physical A4 PDF rendering and page-count enforcement."""

from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pypdf import PdfReader

from careerdemon.schemas.resume_tailoring import ResumeTailoringDraft
from careerdemon.services.resume_pdf import ResumePdfRenderError, render_resume_pdf


def _candidate():
    return SimpleNamespace(
        full_name="Test Candidate",
        email="candidate@example.com",
        headline="Applied AI Engineer",
        education=[
            {
                "qualification": "B.Tech",
                "field_of_study": "Information Technology",
                "institution": "Example University",
                "graduation_date": "2026",
            }
        ],
    )


def _draft(summary="Built AI applications using Python and FastAPI."):
    return ResumeTailoringDraft(
        candidate_id=uuid4(),
        job_id=uuid4(),
        job_title="Applied AI Engineer",
        headline="Applied AI Engineer",
        summary=summary,
        skills_to_highlight=["Python", "FastAPI", "RAG"],
        experience_bullets=[],
        project_bullets=[],
        estimated_word_count=20,
        provider="test",
        model="test-model",
    )


def test_pdf_renderer_generates_exactly_one_a4_page():
    candidate = _candidate()
    draft = _draft()

    pdf = render_resume_pdf(candidate, draft)
    reader = PdfReader(BytesIO(pdf))

    assert len(reader.pages) == 1
    assert reader.pages[0].mediabox.width == pytest.approx(595.27, abs=1)
    assert reader.pages[0].mediabox.height == pytest.approx(841.89, abs=1)
    assert "Test Candidate" in reader.pages[0].extract_text()


def test_pdf_renderer_rejects_content_that_overflows_one_page():
    long_summary = " ".join(["Detailed resume content and measurable delivery."] * 220)

    with pytest.raises(ResumePdfRenderError, match="does not fit on one A4 page"):
        render_resume_pdf(_candidate(), _draft(summary=long_summary))
