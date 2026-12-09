"""Deterministic extraction of contact details explicitly published in job descriptions."""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from careerdemon.database.models import JobPosting, RecruiterContact

EMAIL_PATTERN = re.compile(
    r"(?<![A-Z0-9._%+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![A-Z0-9.-])",
    re.IGNORECASE,
)
LABELED_NAME_PATTERN = re.compile(
    r"(?:recruit(?:ing|ment)? contact|hiring contact|contact person|reach out to)"
    r"\s*[:\-]\s*([A-Z][A-Za-z.' -]{1,70})",
    re.IGNORECASE,
)
LABELED_CONTEXT = re.compile(
    r"(?:recruit(?:ing|ment)?|hiring|talent acquisition|contact|email)",
    re.IGNORECASE,
)


def extract_published_recruiter_contacts(
    session: Session, job: JobPosting
) -> list[RecruiterContact]:
    """Extract only email addresses explicitly present in the public job description."""
    description = job.description_text or ""
    found: list[RecruiterContact] = []
    for match in EMAIL_PATTERN.finditer(description):
        email = match.group(0).rstrip(".,;:")
        existing = session.scalar(
            select(RecruiterContact).where(
                RecruiterContact.job_id == job.id,
                RecruiterContact.email == email.casefold(),
            )
        )
        if existing:
            found.append(existing)
            continue
        start = max(0, match.start() - 120)
        end = min(len(description), match.end() + 120)
        excerpt = " ".join(description[start:end].split())
        context_start = max(0, match.start() - 100)
        context = description[context_start:match.start()]
        name_match = LABELED_NAME_PATTERN.search(context)
        contact_name = (
            " ".join(name_match.group(1).split()).strip(" .,-") if name_match else None
        )
        high_confidence = bool(LABELED_CONTEXT.search(context))
        contact = RecruiterContact(
            job_id=job.id,
            contact_name=contact_name,
            email=email.casefold(),
            contact_type=(
                "recruiting_contact" if high_confidence else "published_job_contact"
            ),
            confidence="high" if high_confidence else "medium",
            source_url=job.canonical_url,
            evidence_excerpt=excerpt[:500],
        )
        session.add(contact)
        found.append(contact)
    session.flush()
    return found
