"""Public job-board clients for Greenhouse and Lever.

These adapters only fetch and normalize public board data. Persistence remains in
services.jobs so all providers share the same validation and deduplication path.
"""

from __future__ import annotations

from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote

import httpx

from careerdemon.schemas.jobs import (
    CompanyIngestInput,
    JobIngestRequest,
    JobPostingIngestInput,
    JobSourceIngestInput,
)

DEFAULT_TIMEOUT_SECONDS = 20.0
USER_AGENT = "CareerDaemon/0.3 (+public job-board ingestion)"


class _HTMLTextExtractor(HTMLParser):
    """Convert provider HTML descriptions into readable plain text."""

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        cleaned = " ".join(data.split())
        if cleaned:
            self.parts.append(cleaned)


def _plain_text(value: str | None) -> str | None:
    if not value:
        return None
    parser = _HTMLTextExtractor()
    parser.feed(value)
    return "\n".join(parser.parts) or None


def _parse_datetime(value: str | int | float | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _work_mode(value: str | None) -> str | None:
    normalized = (value or "").casefold().replace("_", "-")
    if "remote" in normalized:
        return "remote"
    if "hybrid" in normalized:
        return "hybrid"
    if normalized in {"onsite", "on-site", "on site"}:
        return "onsite"
    return None


def _http_client(client: httpx.Client | None) -> tuple[httpx.Client, bool]:
    if client is not None:
        return client, False
    return httpx.Client(
        timeout=DEFAULT_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    ), True


def fetch_greenhouse_jobs(
    *,
    company_name: str,
    board_token: str,
    country: str | None = None,
    company_website_url: str | None = None,
    careers_url: str | None = None,
    client: httpx.Client | None = None,
) -> list[JobIngestRequest]:
    """Fetch and normalize all currently published jobs from a Greenhouse board."""
    token = board_token.strip()
    if not token or "/" in token:
        raise ValueError("board_token must be a non-empty Greenhouse board identifier")
    http, should_close = _http_client(client)
    try:
        response = http.get(
            f"https://boards-api.greenhouse.io/v1/boards/{quote(token, safe='')}/jobs",
            params={"content": "true"},
        )
        response.raise_for_status()
        payload = response.json()
    finally:
        if should_close:
            http.close()

    results = []
    for item in payload.get("jobs", []):
        location = (item.get("location") or {}).get("name")
        job_id = item.get("id")
        url = item.get("absolute_url")
        title = item.get("title")
        if not job_id or not url or not title:
            continue
        results.append(
            JobIngestRequest(
                company=CompanyIngestInput(
                    name=company_name,
                    website_url=company_website_url,
                    careers_url=careers_url,
                ),
                source=JobSourceIngestInput(
                    name=f"Greenhouse: {token}",
                    source_type="greenhouse",
                    base_url=f"https://boards.greenhouse.io/{token}",
                    terms_url="https://www.greenhouse.com/terms",
                ),
                job=JobPostingIngestInput(
                    external_id=str(job_id),
                    title=title,
                    description_text=_plain_text(item.get("content")),
                    canonical_url=url,
                    location=location,
                    country=country,
                    posted_at=_parse_datetime(item.get("updated_at")),
                    raw_payload=item,
                ),
            )
        )
    return results


def fetch_lever_jobs(
    *,
    company_name: str,
    site: str,
    country: str | None = None,
    company_website_url: str | None = None,
    careers_url: str | None = None,
    client: httpx.Client | None = None,
) -> list[JobIngestRequest]:
    """Fetch and normalize all currently published jobs from a Lever site."""
    token = site.strip()
    if not token or "/" in token:
        raise ValueError("site must be a non-empty Lever site identifier")
    http, should_close = _http_client(client)
    try:
        response = http.get(f"https://api.lever.co/v0/postings/{quote(token, safe='')}",
                            params={"mode": "json"})
        response.raise_for_status()
        payload: Any = response.json()
    finally:
        if should_close:
            http.close()

    results = []
    for item in payload if isinstance(payload, list) else []:
        categories = item.get("categories") or {}
        workplace = item.get("workplaceType") or item.get("workplaceTypeLabel")
        location = categories.get("location")
        job_id = item.get("id")
        url = item.get("hostedUrl") or item.get("applyUrl")
        title = item.get("text")
        if not job_id or not url or not title:
            continue
        results.append(
            JobIngestRequest(
                company=CompanyIngestInput(
                    name=company_name,
                    website_url=company_website_url,
                    careers_url=careers_url,
                ),
                source=JobSourceIngestInput(
                    name=f"Lever: {token}",
                    source_type="lever",
                    base_url=f"https://jobs.lever.co/{token}",
                    terms_url="https://www.lever.co/terms",
                ),
                job=JobPostingIngestInput(
                    external_id=str(job_id),
                    title=title,
                    description_text=(
                        item.get("descriptionPlain")
                        or _plain_text(item.get("description"))
                    ),
                    canonical_url=url,
                    location=location,
                    country=country,
                    work_mode=_work_mode(workplace),
                    employment_type=categories.get("commitment"),
                    posted_at=_parse_datetime(item.get("createdAt")),
                    raw_payload=item,
                ),
            )
        )
    return results
