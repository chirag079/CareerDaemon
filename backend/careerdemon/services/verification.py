"""Conservative verification for supported public ATS application URLs."""
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx

from careerdemon.database.models import JobPosting

ALLOWED_HOSTS = {
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
    "jobs.lever.co",
    "api.lever.co",
    "jobs.ashbyhq.com",
    "api.ashbyhq.com",
}


def verify_job_url(job: JobPosting, *, client: httpx.Client | None = None) -> dict:
    """Check a known ATS URL without following redirects or contacting arbitrary hosts."""
    parsed = urlsplit(job.canonical_url)
    host = (parsed.hostname or "").lower()
    checked_at = datetime.now(UTC)
    if parsed.scheme != "https" or host not in ALLOWED_HOSTS:
        return {
            "verification_status": "unknown",
            "verification_http_status": None,
            "verification_note": "URL host is outside the supported ATS verification allowlist.",
            "verification_checked_at": checked_at,
        }

    owns_client = client is None
    http = client or httpx.Client(
        timeout=12.0,
        follow_redirects=False,
        headers={"User-Agent": "CareerDaemon/0.3 (+job-link verification)"},
    )
    try:
        response = http.get(job.canonical_url)
        code = response.status_code
        if 200 <= code < 400:
            state, note = "verified", "The source URL responded successfully."
        elif code in {404, 410}:
            state, note = "expired", "The source reports that this job URL is no longer available."
        else:
            state = "unknown"
            note = f"The source returned HTTP {code}; availability is inconclusive."
    except httpx.HTTPError as exc:
        code = None
        state, note = "unknown", f"Could not verify the source URL: {type(exc).__name__}."
    finally:
        if owns_client:
            http.close()

    return {
        "verification_status": state,
        "verification_http_status": code,
        "verification_note": note,
        "verification_checked_at": checked_at,
    }
