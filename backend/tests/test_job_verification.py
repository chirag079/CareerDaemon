"""Tests for safe job URL verification."""
import httpx

from careerdemon.database.models import JobPosting
from careerdemon.services.verification import verify_job_url


def _job(url):
    return JobPosting(title="Test", canonical_url=url, status="active", raw_payload={})


def test_verification_marks_success_and_not_found():
    ok = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    gone = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(404)))
    try:
        assert verify_job_url(_job("https://jobs.lever.co/acme/1"), client=ok)[
            "verification_status"
        ] == "verified"
        assert verify_job_url(_job("https://jobs.lever.co/acme/1"), client=gone)[
            "verification_status"
        ] == "expired"
    finally:
        ok.close()
        gone.close()


def test_verification_does_not_fetch_arbitrary_hosts():
    result = verify_job_url(_job("https://attacker.example/job"))
    assert result["verification_status"] == "unknown"
    assert "allowlist" in result["verification_note"]


def test_verification_treats_rate_limits_as_inconclusive():
    limited = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(429)))
    try:
        result = verify_job_url(_job("https://jobs.ashbyhq.com/acme/1"), client=limited)
        assert result["verification_status"] == "unknown"
    finally:
        limited.close()
