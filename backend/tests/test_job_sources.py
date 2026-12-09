import httpx
import pytest

from careerdemon.jobs.schemas import SalaryPeriod
from careerdemon.sources.greenhouse import GreenhouseConnector
from careerdemon.sources.lever import LeverConnector


@pytest.mark.asyncio
async def test_greenhouse_connector_normalizes_public_jobs():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "boards-api.greenhouse.io"
        assert request.url.params["content"] == "true"
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 123,
                        "title": "Applied AI Engineer",
                        "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
                        "location": {"name": "Bengaluru, India"},
                        "content": "<p>Build AI systems</p><p>Python required</p>",
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        connector = GreenhouseConnector(client=client)
        jobs = await connector.fetch_jobs("acme", company_name="Acme", limit=10)

    assert len(jobs) == 1
    assert jobs[0].company == "Acme"
    assert jobs[0].title == "Applied AI Engineer"
    assert "Build AI systems" in jobs[0].description
    assert jobs[0].salary.minimum is None


@pytest.mark.asyncio
async def test_lever_connector_normalizes_salary_and_posting_date():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.lever.co"
        return httpx.Response(
            200,
            json=[
                {
                    "id": "job-9",
                    "text": "Backend Engineer",
                    "hostedUrl": "https://jobs.lever.co/acme/job-9",
                    "applyUrl": "https://jobs.lever.co/acme/job-9/apply",
                    "descriptionPlain": "Build backend services",
                    "createdAt": 1_750_000_000_000,
                    "categories": {
                        "location": "Remote, India",
                        "commitment": "Full-time",
                    },
                    "salaryRange": {
                        "min": 1200000,
                        "max": 1800000,
                        "currency": "inr",
                        "interval": "year",
                    },
                }
            ],
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        connector = LeverConnector(client=client)
        jobs = await connector.fetch_jobs("acme", company_name="Acme")

    assert len(jobs) == 1
    job = jobs[0]
    assert job.company == "Acme"
    assert job.location == "Remote, India"
    assert job.salary.currency == "INR"
    assert job.salary.period == SalaryPeriod.YEAR
    assert job.posted_at is not None


@pytest.mark.asyncio
async def test_invalid_board_identifier_is_rejected_before_network_call():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"jobs": []}))
    ) as client:
        connector = GreenhouseConnector(client=client)
        with pytest.raises(ValueError):
            await connector.fetch_jobs("../unexpected")
