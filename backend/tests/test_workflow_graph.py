import pytest

from careerdemon.jobs.schemas import JobPosting
from careerdemon.profiles.schemas import CandidateProfile
from careerdemon.workflow.graph import build_job_hunt_graph


class FakeSource:
    async def fetch_jobs(self, board_id, *, limit=100, company_name=None):
        return [
            JobPosting(
                title="Applied AI Engineer",
                company=company_name or "Acme",
                source_name="fake",
                source_url="https://example.com/jobs/ai",
                country="India",
                work_mode="remote",
                is_open=True,
            )
        ]

    async def close(self):
        return None


@pytest.mark.asyncio
async def test_graph_discovers_validates_assesses_and_ranks():
    graph = build_job_hunt_graph(source_factory=lambda provider: FakeSource())
    result = await graph.ainvoke(
        {
            "source_configs": [
                {"provider": "fake", "board_id": "acme", "company_name": "Acme"}
            ],
            "profile": CandidateProfile(target_roles=["Applied AI Engineer"]).model_dump(),
            "fx_to_inr": {"INR": 1},
        }
    )
    assert len(result["ranked_jobs"]) == 1
    assert result["ranked_jobs"][0]["job"]["company"] == "Acme"
    assert result["ranked_jobs"][0]["fit_assessment"]["eligible"] is True
    assert result["errors"] == []
