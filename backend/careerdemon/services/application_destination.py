"""Normalize and classify user-supplied employer application URLs.

No requests are made from this module. Provider recognition is informational only.
"""
import ipaddress
from urllib.parse import urlsplit, urlunsplit

ATS_DOMAINS = {
    "greenhouse": ("boards.greenhouse.io", "job-boards.greenhouse.io"),
    "lever": ("jobs.lever.co",),
    "ashby": ("jobs.ashbyhq.com",),
    "smartrecruiters": ("jobs.smartrecruiters.com",),
    "workable": ("apply.workable.com",),
    "recruitee": ("recruitee.com",),
    "personio": ("personio.com",),
    "teamtailor": ("teamtailor.com",),
    "breezy": ("breezy.hr",),
    "workday": ("myworkdayjobs.com",),
    "icims": ("icims.com",),
    "oracle": ("oraclecloud.com",),
    "sap_successfactors": ("successfactors.com",),
}


def normalize_application_url(value: str | None) -> str | None:
    """Validate and normalize public HTTP(S) destinations without fetching them."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Application URL must be a string.")
    if not value.strip():
        return None
    raw = value.strip()
    if any(ord(char) < 32 or ord(char) == 127 for char in raw):
        raise ValueError("Application URL must not contain control characters.")
    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Application URL is malformed.") from exc
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc or not hostname:
        raise ValueError("Application URL must be an absolute HTTP or HTTPS URL.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Application URL must not contain embedded credentials.")
    try:
        host = hostname.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError as exc:
        raise ValueError("Application URL contains an invalid hostname.") from exc
    if not host or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Application URL must use a public hostname.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        if not address.is_global:
            raise ValueError("Application URL must not target a private or reserved IP address.")
        normalized_host = f"[{host}]" if address.version == 6 else host
    else:
        if "." not in host or any(not part for part in host.split(".")):
            raise ValueError("Application URL must use a fully qualified public hostname.")
        normalized_host = host
    netloc = normalized_host + (f":{port}" if port is not None else "")
    return urlunsplit((parsed.scheme.lower(), netloc, parsed.path or "/", parsed.query, ""))


def classify_application_destination(value: str | None) -> dict[str, str | None]:
    """Classify by hostname only; no provider ownership or vacancy verification occurs."""
    if value is None or not isinstance(value, str) or not value:
        return {"application_provider": None, "application_destination_type": "not_provided"}
    try:
        host = (urlsplit(value).hostname or "").encode("idna").decode("ascii").lower()
    except (UnicodeError, ValueError):
        host = ""
    for provider, domains in ATS_DOMAINS.items():
        if any(host == domain or host.endswith("." + domain) for domain in domains):
            return {
                "application_provider": provider,
                "application_destination_type": "recognized_ats",
            }
    return {"application_provider": None, "application_destination_type": "external_site"}
