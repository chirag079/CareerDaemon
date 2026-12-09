"""Render a tailored resume as a verified single-page A4 PDF."""

from io import BytesIO
from xml.sax.saxutils import escape

from pypdf import PdfReader
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from careerdemon.schemas.resume_tailoring import ResumeTailoringDraft


class ResumePdfRenderError(ValueError):
    """Raised when the resume cannot be rendered within one A4 page."""


def _paragraph(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text).replace("\n", "<br/>"), style)


def render_resume_pdf(candidate, draft: ResumeTailoringDraft) -> bytes:
    """Create a clean single-column A4 PDF and verify its physical page count."""
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=13 * mm,
        bottomMargin=13 * mm,
        title=f"{candidate.full_name} - Resume",
        author=candidate.full_name,
    )

    base = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "ResumeName", parent=base["Title"], fontName="Helvetica-Bold",
        fontSize=17, leading=19, alignment=TA_CENTER, spaceAfter=2,
    )
    contact_style = ParagraphStyle(
        "ResumeContact", parent=base["Normal"], fontSize=8, leading=10,
        alignment=TA_CENTER, spaceAfter=5,
    )
    headline_style = ParagraphStyle(
        "ResumeHeadline", parent=base["Normal"], fontName="Helvetica-Bold",
        fontSize=10, leading=12, alignment=TA_CENTER, spaceAfter=5,
    )
    section_style = ParagraphStyle(
        "ResumeSection", parent=base["Heading2"], fontName="Helvetica-Bold",
        fontSize=10, leading=12, spaceBefore=5, spaceAfter=2,
    )
    body_style = ParagraphStyle(
        "ResumeBody", parent=base["BodyText"], fontName="Helvetica",
        fontSize=9, leading=11, spaceAfter=2,
    )
    bullet_style = ParagraphStyle(
        "ResumeBullet", parent=body_style, leftIndent=10, firstLineIndent=-7,
        spaceAfter=2,
    )

    story = [_paragraph(candidate.full_name, name_style)]
    contact = " | ".join(value for value in (candidate.email,) if value)
    if contact:
        story.append(_paragraph(contact, contact_style))
    if draft.headline or candidate.headline:
        story.append(_paragraph(draft.headline or candidate.headline, headline_style))

    def section(title: str, entries: list[str]) -> None:
        if not entries:
            return
        story.append(_paragraph(title.upper(), section_style))
        story.extend(_paragraph("• " + entry, bullet_style) for entry in entries)

    if draft.summary.strip():
        section("Professional Summary", [draft.summary])
    section("Technical Skills", [", ".join(draft.skills_to_highlight)])
    section("Experience", [item.text for item in draft.experience_bullets])
    section("Projects", [item.text for item in draft.project_bullets])

    if candidate.education:
        education_lines = []
        for item in candidate.education:
            parts = [
                item.get(key)
                for key in ("qualification", "field_of_study", "institution", "graduation_date")
                if item.get(key)
            ]
            if parts:
                education_lines.append(" | ".join(parts))
        section("Education", education_lines)

    try:
        document.build(story)
        pdf_bytes = buffer.getvalue()
        page_count = len(PdfReader(BytesIO(pdf_bytes)).pages)
    except Exception as exc:
        raise ResumePdfRenderError("The resume PDF could not be generated.") from exc

    if page_count != 1:
        raise ResumePdfRenderError(
            "The resume content does not fit on one A4 page at readable font sizes. "
            "Reduce or prioritise content before exporting."
        )
    return pdf_bytes
