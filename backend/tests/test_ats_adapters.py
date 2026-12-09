"""Unit tests for public ATS board adapters."""

import httpx

from careerdemon.services.ats import fetch_greenhouse_jobs, fetch_lever_jobs


def _client(payload, requests):
    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_greenhouse_adapter_normalizes_board_payload():
    requests = []
    client = _client(
        {
            "jobs": [
                {
                    "id": 123,
                    "title": "Applied AI Engineer",
                    "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
                    "location": {"name": "Bengaluru, India"},
                    "updated_at": "2026-12-01T10:30:00Z",
                    "content": "<p>Build <strong>AI</strong> systems.</p>",
                }
            ]
        },
        requests,
    )
    try:
        jobs = fetch_greenhouse_jobs(
            company_name="Acme",
            board_token="acme",
            country="India",
            client=client,
        )
    finally:
        client.close()

    assert len(jobs) == 1
    assert jobs[0].source.source_type == "greenhouse"
    assert jobs[0].job.external_id == "123"
    assert jobs[0].job.title == "Applied AI Engineer"
    assert jobs[0].job.description_text == "Build\nAI\nsystems."
    assert jobs[0].job.country == "India"
    assert requests[0].url.host == "boards-api.greenhouse.io"
    assert requests[0].url.params["content"] == "true"


def test_lever_adapter_normalizes_board_payload():
    requests = []
    client = _client(
        [
            {
                "id": "lever-456",
                "text": "Forward Deployed Engineer",
                "hostedUrl": "https://jobs.lever.co/acme/lever-456",
                "description": "<div>Work with customers.</div>",
                "categories": {
                    "location": "Remote - India",
                    "commitment": "Full-time",
                },
                "workplaceType": "remote",
                "createdAt": 1796121000000,
            }
        ],
        requests,
    )
    try:
        jobs = fetch_lever_jobs(
            company_name="Acme",
            site="acme",
            country="India",
            client=client,
        )
    finally:
        client.close()

    assert len(jobs) == 1
    assert jobs[0].source.source_type == "lever"
    assert jobs[0].job.external_id == "lever-456"
    assert jobs[0].job.work_mode == "remote"
    assert jobs[0].job.employment_type == "Full-time"
    assert jobs[0].job.description_text == "Work with customers."
    assert requests[0].url.host == "api.lever.co"


def test_adapters_skip_incomplete_records_and_validate_board_identifiers():
    requests = []
    client = _client({"jobs": [{"title": "Missing URL"}]}, requests)
    try:
        jobs = fetch_greenhouse_jobs(
            company_name="Acme",
            board_token="acme",
            client=client,
        )
    finally:
        client.close()

    assert jobs == []

    try:
        fetch_lever_jobs(company_name="Acme", site="../other")
    except ValueError as exc:
        assert "site" in str(exc)
    else:
        raise AssertionError("Invalid Lever site identifier should be rejected")
