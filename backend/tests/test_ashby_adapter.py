"""Tests for Ashby public board ingestion."""
import httpx

from careerdemon.services.ashby import fetch_ashby_jobs


def test_ashby_adapter_maps_public_job_payload():
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(
        200, json={"jobs": [{
            "id": "abc-123", "title": "AI Engineer",
            "jobUrl": "https://jobs.ashbyhq.com/acme/abc-123",
            "location": "Bengaluru, India", "workplaceType": "Hybrid",
            "descriptionPlain": "Build AI systems.", "isListed": True,
        }]}
    )))
    try:
        jobs = fetch_ashby_jobs(
            company_name="Acme", board_id="acme", country="India", client=client
        )
    finally:
        client.close()
    assert len(jobs) == 1
    assert jobs[0].source.source_type == "ashby"
    assert jobs[0].job.work_mode == "hybrid"
    assert jobs[0].job.external_id == "abc-123"


def test_ashby_adapter_skips_unlisted_and_invalid_board():
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(
        200, json={"jobs": [{"id": "x", "title": "Hidden", "jobUrl": "https://example.com/x",
                            "isListed": False}]}
    )))
    try:
        assert fetch_ashby_jobs(company_name="Acme", board_id="acme", client=client) == []
    finally:
        client.close()
    try:
        fetch_ashby_jobs(company_name="Acme", board_id="../private")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid board id must be rejected")
