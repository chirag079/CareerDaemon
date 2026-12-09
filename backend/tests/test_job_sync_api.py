"""API tests for syncing public Greenhouse and Lever job boards."""

import httpx
from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app
from careerdemon.schemas.jobs import JobIngestRequest


def _ingest_request(source_type="greenhouse"):
    source_name = "Greenhouse: acme" if source_type == "greenhouse" else "Lever: acme"
    base_url = (
        "https://boards.greenhouse.io/acme"
        if source_type == "greenhouse"
        else "https://jobs.lever.co/acme"
    )
    return JobIngestRequest.model_validate(
        {
            "company": {"name": "Acme"},
            "source": {
                "name": source_name,
                "source_type": source_type,
                "base_url": base_url,
            },
            "job": {
                "external_id": "job-123",
                "title": "Applied AI Engineer",
                "canonical_url": "https://jobs.example.com/job-123",
                "country": "India",
                "work_mode": "remote",
            },
        }
    )


def _client_for_session(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_greenhouse_sync_persists_jobs_and_reports_updates(db_session, monkeypatch):
    client = _client_for_session(db_session)
    monkeypatch.setattr(
        "careerdemon.main.fetch_greenhouse_jobs",
        lambda **kwargs: [_ingest_request()],
    )
    payload = {
        "company_name": "Acme",
        "board_token": "acme",
        "country": "India",
    }
    try:
        first = client.post("/api/v1/jobs/sync/greenhouse", json=payload)
        assert first.status_code == 200
        assert first.json() == {"fetched": 1, "created": 1, "updated": 0}

        second = client.post("/api/v1/jobs/sync/greenhouse", json=payload)
        assert second.status_code == 200
        assert second.json() == {"fetched": 1, "created": 0, "updated": 1}

        listed = client.get("/api/v1/jobs")
        assert listed.status_code == 200
        assert len(listed.json()) == 1
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_lever_sync_persists_jobs(db_session, monkeypatch):
    client = _client_for_session(db_session)
    monkeypatch.setattr(
        "careerdemon.main.fetch_lever_jobs",
        lambda **kwargs: [_ingest_request("lever")],
    )
    try:
        response = client.post(
            "/api/v1/jobs/sync/lever",
            json={"company_name": "Acme", "site": "acme", "country": "India"},
        )
        assert response.status_code == 200
        assert response.json() == {"fetched": 1, "created": 1, "updated": 0}
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_greenhouse_sync_maps_provider_errors_to_bad_gateway(db_session, monkeypatch):
    client = _client_for_session(db_session)

    def fail_fetch(**kwargs):
        raise httpx.ConnectError("provider unavailable")

    monkeypatch.setattr("careerdemon.main.fetch_greenhouse_jobs", fail_fetch)
    try:
        response = client.post(
            "/api/v1/jobs/sync/greenhouse",
            json={"company_name": "Acme", "board_token": "acme"},
        )
        assert response.status_code == 502
        assert response.json()["detail"] == "Greenhouse job board could not be reached."
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)
