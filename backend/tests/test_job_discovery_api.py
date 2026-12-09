"""API tests for multi-source discovery and job verification."""
import httpx
from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app


def _client(db_session):
    def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_multi_source_sync_continues_after_one_provider_fails(db_session, monkeypatch):
    from careerdemon.schemas.jobs import JobIngestRequest

    def greenhouse(**kwargs):
        return [JobIngestRequest.model_validate({
            "company": {"name": "Acme"},
            "source": {"name": "Greenhouse: acme", "source_type": "greenhouse",
                       "base_url": "https://boards.greenhouse.io/acme"},
            "job": {"external_id": "1", "title": "AI Engineer",
                    "canonical_url": "https://boards.greenhouse.io/acme/jobs/1",
                    "country": "India"},
        })]

    def lever(**kwargs):
        raise httpx.ConnectError("unavailable")

    monkeypatch.setattr("careerdemon.api.discovery.fetch_greenhouse_jobs", greenhouse)
    monkeypatch.setattr("careerdemon.api.discovery.fetch_lever_jobs", lever)
    client = _client(db_session)
    try:
        response = client.post("/api/v1/jobs/discover/sync", json={"sources": [
            {"provider": "greenhouse", "company_name": "Acme", "board_id": "acme"},
            {"provider": "lever", "company_name": "Broken Co", "board_id": "broken"},
        ]})
        assert response.status_code == 200
        data = response.json()
        assert data["fetched"] == 1
        assert data["created"] == 1
        assert data["failed_sources"] == 1
        assert data["sources"][1]["error"].startswith("ConnectError")
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_verification_endpoint_updates_job_and_returns_state(db_session, monkeypatch):
    from careerdemon.database.models import Company, JobPosting, JobSource
    from careerdemon.services.jobs import normalize_company_name

    company = Company(name="Acme", normalized_name=normalize_company_name("Acme"))
    source = JobSource(name="Lever: acme", source_type="lever",
                       base_url="https://jobs.lever.co/acme")
    db_session.add_all([company, source])
    db_session.flush()
    job = JobPosting(company_id=company.id, source_id=source.id, external_id="1",
                     title="AI Engineer", canonical_url="https://jobs.lever.co/acme/1",
                     status="active", raw_payload={})
    db_session.add(job)
    db_session.commit()

    def verified(_job):
        from datetime import UTC, datetime
        return {"verification_status": "verified", "verification_http_status": 200,
                "verification_note": "The source URL responded successfully.",
                "verification_checked_at": datetime.now(UTC)}

    monkeypatch.setattr("careerdemon.api.discovery.verify_job_url", verified)
    client = _client(db_session)
    try:
        response = client.post("/api/v1/jobs/verify", json={"job_ids": [str(job.id)]})
        assert response.status_code == 200
        assert response.json()["verified"] == 1
        assert response.json()["results"][0]["verification_status"] == "verified"
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)
