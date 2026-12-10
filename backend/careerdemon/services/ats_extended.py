"""Additional public ATS job-board adapters.

These integrations read only publicly exposed company-board feeds. They do not
crawl authenticated portals or infer board identifiers.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote

import httpx

from careerdemon.schemas.jobs import (
    CompanyIngestInput,
    JobIngestRequest,
    JobPostingIngestInput,
    JobSourceIngestInput,
)
from careerdemon.services.ats import (
    DEFAULT_TIMEOUT_SECONDS,
    USER_AGENT,
    _parse_datetime,
    _plain_text,
    _work_mode,
)


def _client(client: httpx.Client | None) -> tuple[httpx.Client, bool]:
    if client is not None:
        return client, False
    return httpx.Client(
        timeout=DEFAULT_TIMEOUT_SECONDS,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/xml, application/rss+xml",
        },
    ), True


def _identifier(value: str, provider: str) -> str:
    token = value.strip()
    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
    if not token or len(token) > 180 or any(ch not in allowed for ch in token):
        raise ValueError(f"Invalid {provider} board identifier")
    return token


def _job(
    provider: str,
    board_id: str,
    company_name: str,
    item: dict[str, Any],
    *,
    country: str | None,
    website: str | None,
    careers: str | None,
    title: str | None,
    url: str | None,
    external_id: str | int | None,
    description: str | None = None,
    location: str | None = None,
    work_mode: str | None = None,
    employment_type: str | None = None,
    posted_at: datetime | None = None,
) -> JobIngestRequest | None:
    if not title or not url:
        return None
    return JobIngestRequest(
        company=CompanyIngestInput(name=company_name, website_url=website, careers_url=careers),
        source=JobSourceIngestInput(
            name=f"{provider.title()}: {board_id}",
            source_type=provider,
            base_url=_base_url(provider, board_id),
            terms_url=None,
        ),
        job=JobPostingIngestInput(
            external_id=str(external_id) if external_id is not None else None,
            title=title,
            description_text=_plain_text(description) if description else None,
            canonical_url=url,
            location=location,
            country=country,
            work_mode=work_mode,
            employment_type=employment_type,
            posted_at=posted_at,
            raw_payload=item,
        ),
    )


def _base_url(provider: str, board_id: str) -> str:
    patterns = {
        "smartrecruiters": f"https://jobs.smartrecruiters.com/{board_id}",
        "workable": f"https://apply.workable.com/{board_id}",
        "recruitee": f"https://{board_id}.recruitee.com",
        "personio": f"https://{board_id}.jobs.personio.com",
        "teamtailor": f"https://{board_id}.teamtailor.com",
        "breezy": f"https://{board_id}.breezy.hr",
        "remotive": "https://remotive.com/remote-jobs",
        "arbeitnow": "https://www.arbeitnow.com",
        "remoteok": "https://remoteok.com",
    }
    return patterns[provider]


def fetch_smartrecruiters_jobs(*, company_name: str, board_id: str, country: str | None = None,
    company_website_url: str | None = None, careers_url: str | None = None,
    client: httpx.Client | None = None) -> list[JobIngestRequest]:
    token = _identifier(board_id, "SmartRecruiters")
    http, close = _client(client)
    results: list[JobIngestRequest] = []
    try:
        offset = 0
        while offset < 1000:
            response = http.get(
                f"https://api.smartrecruiters.com/v1/companies/{quote(token, safe='')}/postings",
                params={"limit": 100, "offset": offset},
            )
            response.raise_for_status()
            payload = response.json()
            rows = payload.get("content", []) if isinstance(payload, dict) else []
            if not isinstance(rows, list) or not rows:
                break
            for item in rows:
                location_data = item.get("location") or {}
                parts = (location_data.get(key) for key in ("city", "region", "country"))
                location = ", ".join(str(part) for part in parts if part)
                job = _job("smartrecruiters", token, company_name, item, country=country,
                    website=company_website_url, careers=careers_url, title=item.get("name"),
                    url=item.get("ref") or item.get("applyUrl"), external_id=item.get("id"),
                    location=location or None, posted_at=_parse_datetime(item.get("releasedDate")))
                if job:
                    results.append(job)
            offset += len(rows)
            total = payload.get("totalFound", offset) if isinstance(payload, dict) else offset
            if offset >= total or len(rows) < 100:
                break
    finally:
        if close:
            http.close()
    return results


def fetch_workable_jobs(*, company_name: str, board_id: str, country: str | None = None,
    company_website_url: str | None = None, careers_url: str | None = None,
    client: httpx.Client | None = None) -> list[JobIngestRequest]:
    token = _identifier(board_id, "Workable")
    http, close = _client(client)
    try:
        response = http.get(
            f"https://apply.workable.com/api/v1/widget/accounts/{quote(token, safe='')}",
                            params={"details": "true"})
        response.raise_for_status()
        payload = response.json()
    finally:
        if close:
            http.close()
    rows = payload.get("jobs", []) if isinstance(payload, dict) else []
    results = []
    for item in rows if isinstance(rows, list) else []:
        location_data = item.get("location") or {}
        location = location_data.get("location_str") or location_data.get("city")
        job = _job("workable", token, company_name, item, country=country,
            website=company_website_url, careers=careers_url, title=item.get("title"),
            url=item.get("url") or item.get("application_url"),
            external_id=item.get("shortcode") or item.get("id"),
            description=item.get("description"), location=location,
            work_mode=_work_mode(item.get("workplace") or item.get("workplace_type")),
            employment_type=item.get("employment_type"),
            posted_at=_parse_datetime(item.get("created_at")),
        )
        if job:
            results.append(job)
    return results


def fetch_recruitee_jobs(*, company_name: str, board_id: str, country: str | None = None,
    company_website_url: str | None = None, careers_url: str | None = None,
    client: httpx.Client | None = None) -> list[JobIngestRequest]:
    token = _identifier(board_id, "Recruitee")
    http, close = _client(client)
    try:
        response = http.get(f"https://{quote(token, safe='')}.recruitee.com/api/offers/")
        response.raise_for_status()
        payload = response.json()
    finally:
        if close:
            http.close()
    rows = payload.get("offers", []) if isinstance(payload, dict) else []
    results = []
    for item in rows if isinstance(rows, list) else []:
        location = item.get("location") or {}
        job = _job("recruitee", token, company_name, item, country=country,
            website=company_website_url, careers=careers_url, title=item.get("title"),
            url=item.get("careers_url") or item.get("url"), external_id=item.get("id"),
            description=item.get("description") or item.get("requirements"),
            location=location.get("city") if isinstance(location, dict) else str(location),
            employment_type=item.get("employment_type"),
            posted_at=_parse_datetime(item.get("published_at")),
        )
        if job:
            results.append(job)
    return results


def _xml_value(element: ET.Element, name: str) -> str | None:
    node = element.find(name)
    return " ".join("".join(node.itertext()).split()) if node is not None else None


def fetch_personio_jobs(*, company_name: str, board_id: str, country: str | None = None,
    company_website_url: str | None = None, careers_url: str | None = None,
    client: httpx.Client | None = None) -> list[JobIngestRequest]:
    token = _identifier(board_id, "Personio")
    http, close = _client(client)
    try:
        response = http.get(
            f"https://{quote(token, safe='')}.jobs.personio.com/xml",
            params={"language": "en"},
        )
        response.raise_for_status()
        root = ET.fromstring(response.text)
    finally:
        if close:
            http.close()
    results = []
    for item in root.findall(".//position"):
        title = _xml_value(item, "name") or _xml_value(item, "title")
        url = _xml_value(item, "jobUrl") or _xml_value(item, "url")
        position_id = _xml_value(item, "id")
        if not url and position_id:
            url = f"https://{token}.jobs.personio.com/job/{position_id}"
        record = {child.tag: "".join(child.itertext()) for child in list(item)}
        job = _job("personio", token, company_name, record, country=country,
            website=company_website_url, careers=careers_url, title=title, url=url,
            external_id=position_id,
            description=_xml_value(item, "jobDescriptions") or _xml_value(item, "description"),
            location=_xml_value(item, "office") or _xml_value(item, "location"),
            employment_type=_xml_value(item, "employmentType"))
        if job:
            results.append(job)
    return results


def fetch_teamtailor_jobs(*, company_name: str, board_id: str, country: str | None = None,
    company_website_url: str | None = None, careers_url: str | None = None,
    client: httpx.Client | None = None) -> list[JobIngestRequest]:
    token = _identifier(board_id, "Teamtailor")
    http, close = _client(client)
    try:
        response = http.get(f"https://{quote(token, safe='')}.teamtailor.com/jobs.rss")
        response.raise_for_status()
        root = ET.fromstring(response.text)
    finally:
        if close:
            http.close()
    results = []
    for item in root.findall(".//item"):
        title = item.findtext("title")
        url = item.findtext("link")
        description = item.findtext("description")
        guid = item.findtext("guid")
        pub_date = item.findtext("pubDate")
        posted = None
        if pub_date:
            try:
                posted = parsedate_to_datetime(pub_date)
            except (TypeError, ValueError, OverflowError):
                posted = None
        record = {child.tag: "".join(child.itertext()) for child in list(item)}
        job = _job("teamtailor", token, company_name, record, country=country,
            website=company_website_url, careers=careers_url, title=title, url=url,
            external_id=guid or url, description=description, posted_at=posted)
        if job:
            results.append(job)
    return results


def fetch_breezy_jobs(*, company_name: str, board_id: str, country: str | None = None,
    company_website_url: str | None = None, careers_url: str | None = None,
    client: httpx.Client | None = None) -> list[JobIngestRequest]:
    token = _identifier(board_id, "Breezy HR")
    http, close = _client(client)
    try:
        response = http.get(f"https://{quote(token, safe='')}.breezy.hr/json")
        response.raise_for_status()
        payload = response.json()
    finally:
        if close:
            http.close()
    rows = payload if isinstance(payload, list) else []
    results = []
    for item in rows:
        location = item.get("location") or {}
        job = _job("breezy", token, company_name, item, country=country,
            website=company_website_url, careers=careers_url,
            title=item.get("name") or item.get("title"),
            url=item.get("url") or item.get("apply_url"),
            external_id=item.get("_id") or item.get("id"),
            description=item.get("description"),
            location=location.get("name") if isinstance(location, dict) else str(location),
            posted_at=_parse_datetime(item.get("published_date") or item.get("created_at")))
        if job:
            results.append(job)
    return results


def fetch_remotive_jobs(*, company_name: str = "Remotive", board_id: str = "all",
    country: str | None = None, company_website_url: str | None = None,
    careers_url: str | None = None, client: httpx.Client | None = None) -> list[JobIngestRequest]:
    """Fetch the public global remote-jobs feed from Remotive."""
    token = _identifier(board_id, "Remotive")
    http, close = _client(client)
    try:
        response = http.get("https://remotive.com/api/remote-jobs", params={"limit": 100})
        response.raise_for_status()
        payload = response.json()
    finally:
        if close:
            http.close()
    results = []
    for item in payload.get("jobs", []) if isinstance(payload, dict) else []:
        company = item.get("company_name") or company_name
        job = _job("remotive", token, company, item, country=country,
            website=None, careers=careers_url, title=item.get("title"), url=item.get("url"),
            external_id=item.get("id"), description=item.get("description"),
            location=item.get("candidate_required_location") or "Remote",
            work_mode="remote", employment_type=item.get("job_type"),
            posted_at=_parse_datetime(item.get("publication_date")))
        if job:
            results.append(job)
    return results


def fetch_arbeitnow_jobs(*, company_name: str = "Arbeitnow", board_id: str = "all",
    country: str | None = None, company_website_url: str | None = None,
    careers_url: str | None = None, client: httpx.Client | None = None) -> list[JobIngestRequest]:
    """Fetch the public Arbeitnow job-board API feed."""
    token = _identifier(board_id, "Arbeitnow")
    http, close = _client(client)
    try:
        response = http.get("https://www.arbeitnow.com/api/job-board-api")
        response.raise_for_status()
        payload = response.json()
    finally:
        if close:
            http.close()
    results = []
    for item in payload.get("data", []) if isinstance(payload, dict) else []:
        company = item.get("company_name") or company_name
        remote = bool(item.get("remote"))
        job = _job("arbeitnow", token, company, item, country=country,
            website=None, careers=careers_url, title=item.get("title"), url=item.get("url"),
            external_id=item.get("slug") or item.get("url"), description=item.get("description"),
            location=item.get("location") or ("Remote" if remote else None),
            work_mode="remote" if remote else None,
            posted_at=_parse_datetime(item.get("created_at")),
        )
        if job:
            results.append(job)
    return results


def fetch_remoteok_jobs(*, company_name: str = "Remote OK", board_id: str = "all",
    country: str | None = None, company_website_url: str | None = None,
    careers_url: str | None = None, client: httpx.Client | None = None) -> list[JobIngestRequest]:
    """Fetch Remote OK's public JSON feed, skipping its metadata preamble."""
    token = _identifier(board_id, "Remote OK")
    http, close = _client(client)
    try:
        response = http.get("https://remoteok.com/api")
        response.raise_for_status()
        payload = response.json()
    finally:
        if close:
            http.close()
    results = []
    rows = payload[1:] if isinstance(payload, list) and payload else []
    for item in rows:
        if not isinstance(item, dict):
            continue
        company = item.get("company") or company_name
        title = item.get("position")
        slug = item.get("slug")
        url = item.get("url") or (
            f"https://remoteok.com/remote-jobs/{slug}" if slug else None
        )
        job = _job("remoteok", token, company, item, country=country,
            website=None, careers=careers_url, title=title, url=url,
            external_id=item.get("id") or item.get("slug"), description=item.get("description"),
            location=item.get("location") or "Remote", work_mode="remote",
            posted_at=_parse_datetime(item.get("date")))
        if job:
            results.append(job)
    return results
