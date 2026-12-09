"""Public Ashby job-board adapter."""
from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from careerdemon.schemas.jobs import (
    CompanyIngestInput,
    JobIngestRequest,
    JobPostingIngestInput,
    JobSourceIngestInput,
)
from careerdemon.services.ats import DEFAULT_TIMEOUT_SECONDS, USER_AGENT, _plain_text


def fetch_ashby_jobs(
    *,
    company_name: str,
    board_id: str,
    country: str | None = None,
    company_website_url: str | None = None,
    careers_url: str | None = None,
    client: httpx.Client | None = None,
) -> list[JobIngestRequest]:
    """Fetch currently published jobs from an Ashby public job board."""
    token = board_id.strip()
    if not token or "/" in token:
        raise ValueError("board_id must be a non-empty Ashby board identifier")
    owns_client = client is None
    http = client or httpx.Client(
        timeout=DEFAULT_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        response = http.get(
            f"https://api.ashbyhq.com/posting-api/job-board/{quote(token, safe='')}"
        )
        response.raise_for_status()
        payload: Any = response.json()
    finally:
        if owns_client:
            http.close()

    results: list[JobIngestRequest] = []
    for item in payload.get("jobs", []) if isinstance(payload, dict) else []:
        if not item.get("isListed", True):
            continue
        job_id = item.get("id")
        title = item.get("title")
        url = item.get("jobUrl") or item.get("applyUrl")
        if not job_id or not title or not url:
            continue
        location = item.get("location") or item.get("locationName")
        workplace = (item.get("workplaceType") or "").casefold()
        work_mode = (
            "remote" if "remote" in workplace
            else "hybrid" if "hybrid" in workplace
            else "onsite" if "onsite" in workplace or "on-site" in workplace
            else None
        )
        results.append(
            JobIngestRequest(
                company=CompanyIngestInput(
                    name=company_name,
                    website_url=str(company_website_url) if company_website_url else None,
                    careers_url=str(careers_url) if careers_url else None,
                ),
                source=JobSourceIngestInput(
                    name=f"Ashby: {token}",
                    source_type="ashby",
                    base_url=f"https://jobs.ashbyhq.com/{token}",
                    terms_url="https://www.ashbyhq.com/terms",
                ),
                job=JobPostingIngestInput(
                    external_id=str(job_id),
                    title=title,
                    description_text=(
                        item.get("descriptionPlain")
                        or _plain_text(item.get("descriptionHtml"))
                    ),
                    canonical_url=url,
                    location=location,
                    country=country,
                    work_mode=work_mode,
                    employment_type=item.get("employmentType"),
                    raw_payload=item,
                ),
            )
        )
    return results
