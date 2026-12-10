"""Evidence-backed discovery of public ATS board references."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urlparse

import httpx

from careerdemon.services.ats import DEFAULT_TIMEOUT_SECONDS, USER_AGENT

PROVIDERS = {
    "greenhouse": re.compile(
        r"(?:boards\.greenhouse\.io|job-boards\.greenhouse\.io)/([A-Za-z0-9_-]+)", re.I
    ),
    "lever": re.compile(r"(?:jobs|api)\.lever\.co/(?:postings/)?([A-Za-z0-9_-]+)", re.I),
    "ashby": re.compile(
        r"(?:jobs|api)\.ashbyhq\.com/(?:posting-api/job-board/)?([A-Za-z0-9_-]+)", re.I
    ),
    "smartrecruiters": re.compile(r"jobs\.smartrecruiters\.com/([A-Za-z0-9_-]+)", re.I),
    "workable": re.compile(r"apply\.workable\.com/([A-Za-z0-9_-]+)", re.I),
    "recruitee": re.compile(r"https?://([A-Za-z0-9_-]+)\.recruitee\.com", re.I),
    "personio": re.compile(r"https?://([A-Za-z0-9_-]+)\.jobs\.personio\.(?:de|com)", re.I),
    "teamtailor": re.compile(r"https?://([A-Za-z0-9_-]+)\.teamtailor\.com", re.I),
    "breezy": re.compile(r"https?://([A-Za-z0-9_-]+)\.breezy\.hr", re.I),
}


@dataclass(frozen=True)
class BoardReference:
    provider: str
    board_id: str
    board_url: str
    evidence_excerpt: str


@dataclass(frozen=True)
class BoardVerification:
    verified: bool
    http_status: int | None
    job_count: int | None
    note: str


def _safe_public_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Careers page must be an absolute HTTP(S) URL.")
    host = parsed.hostname.casefold()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise ValueError("Local and private network URLs are not accepted.")
    if host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("Local and private network URLs are not accepted.")
    try:
        address = ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Careers page must resolve to a public address.")
    if parsed.username or parsed.password:
        raise ValueError("Credentials in careers page URLs are not accepted.")
    if parsed.port not in {None, 80, 443}:
        raise ValueError("Careers page URLs may only use standard HTTP(S) ports.")
    return value


def discover_board_references(
    careers_url: str,
    *,
    client: httpx.Client | None = None,
) -> list[BoardReference]:
    """Inspect one public careers page for explicit ATS links and provider URLs."""
    url = _safe_public_url(careers_url)
    owns_client = client is None
    http = client or httpx.Client(
        timeout=DEFAULT_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
        follow_redirects=True,
    )
    try:
        response = http.get(url, follow_redirects=False)
        response.raise_for_status()
        html = response.text[:2_000_000]
        final_url = urlparse(str(response.url))
        final_host = (final_url.hostname or "").casefold()
        original_host = (urlparse(url).hostname or "").casefold()
        if final_host != original_host:
            raise ValueError("Careers page redirected to a different host; refusing inspection.")
        try:
            resolved = ip_address(final_host)
        except ValueError:
            resolved = None
        if resolved is not None and not resolved.is_global:
            raise ValueError("Careers page resolved to a non-public address.")
    finally:
        if owns_client:
            http.close()

    references: dict[tuple[str, str], BoardReference] = {}
    # Match literal provider URLs present in public page markup; no slug guessing.
    for provider, pattern in PROVIDERS.items():
        for match in pattern.finditer(html):
            board_id = match.group(1)
            raw_url = match.group(0)
            board_hosts = {
                "greenhouse": f"https://boards.greenhouse.io/{board_id}",
                "lever": f"https://jobs.lever.co/{board_id}",
                "ashby": f"https://jobs.ashbyhq.com/{board_id}",
                "smartrecruiters": f"https://jobs.smartrecruiters.com/{board_id}",
                "workable": f"https://apply.workable.com/{board_id}",
                "recruitee": f"https://{board_id}.recruitee.com",
                "personio": f"https://{board_id}.jobs.personio.de",
                "teamtailor": f"https://{board_id}.teamtailor.com",
                "breezy": f"https://{board_id}.breezy.hr",
            }
            board_url = board_hosts[provider]
            if provider == "personio" and ".jobs.personio.com" in raw_url.casefold():
                board_url = f"https://{board_id}.jobs.personio.com"
            references[(provider, board_id.casefold())] = BoardReference(
                provider=provider,
                board_id=board_id,
                board_url=board_url,
                evidence_excerpt=" ".join(raw_url.split())[:240],
            )
    return sorted(references.values(), key=lambda item: (item.provider, item.board_id.casefold()))


def verify_board_reference(
    provider: str,
    board_id: str,
    *,
    client: httpx.Client | None = None,
) -> BoardVerification:
    """Verify a board against its public provider API; unknown responses stay unverified."""
    if provider not in PROVIDERS:
        raise ValueError("Unsupported ATS provider.")
    if not board_id or not re.fullmatch(r"[A-Za-z0-9_-]+", board_id):
        raise ValueError("Invalid board identifier.")
    owns_client = client is None
    http = client or httpx.Client(
        timeout=DEFAULT_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    urls = {
        "greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs",
        "lever": f"https://api.lever.co/v0/postings/{board_id}?mode=json",
        "ashby": f"https://api.ashbyhq.com/posting-api/job-board/{board_id}",
        "smartrecruiters": (
            f"https://api.smartrecruiters.com/v1/companies/{board_id}/postings?limit=1"
        ),
        "workable": f"https://apply.workable.com/api/v1/widget/accounts/{board_id}?details=true",
        "recruitee": f"https://{board_id}.recruitee.com/api/offers/",
        "personio": f"https://{board_id}.jobs.personio.de/xml?language=en",
        "teamtailor": f"https://{board_id}.teamtailor.com/jobs.rss",
        "breezy": f"https://{board_id}.breezy.hr/json",
    }
    try:
        response = http.get(urls[provider], follow_redirects=False)
        if provider == "personio" and response.status_code in {404, 410}:
            response = http.get(
                f"https://{board_id}.jobs.personio.com/xml?language=en",
                follow_redirects=False,
            )
        status = response.status_code
        if status != 200:
            return BoardVerification(False, status, None, "Provider did not confirm this board.")
        if provider in {"personio", "teamtailor"}:
            root = ET.fromstring(response.text)
            row_path = ".//position" if provider == "personio" else ".//item"
            rows = root.findall(row_path)
            known_feed = root.tag.casefold() in {
                "workzag", "workzag-jobs", "positions", "rss", "feed"
            }
            valid = known_feed or bool(rows)
            count = len(rows) if valid else None
        else:
            payload = response.json()
            if provider == "lever":
                valid = isinstance(payload, list)
                count = len(payload) if valid else None
            elif provider == "breezy":
                valid = isinstance(payload, list)
                count = len(payload) if valid else None
            else:
                key = {
                    "greenhouse": "jobs",
                    "ashby": "jobs",
                    "smartrecruiters": "content",
                    "workable": "jobs",
                    "recruitee": "offers",
                }[provider]
                valid = isinstance(payload, dict) and isinstance(payload.get(key), list)
                count = len(payload.get(key, [])) if valid else None
        return BoardVerification(
            verified=valid,
            http_status=status,
            job_count=count,
            note=(
                "Public provider API confirmed the board."
                if valid
                else "Provider response shape was unexpected."
            ),
        )
    except (httpx.HTTPError, ValueError, ET.ParseError):
        return BoardVerification(
            False, None, None, "Could not verify this board with its provider API."
        )
    finally:
        if owns_client:
            http.close()
