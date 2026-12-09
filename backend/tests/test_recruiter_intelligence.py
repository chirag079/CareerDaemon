"""Tests for saved source registry and grounded recruiter contact extraction."""
from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app


def _client(db_session):
    def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_register_and_toggle_discovery_source(db_session):
    client = _client(db_session)
    try:
        response = client.post("/api/v1/discovery-sources", json={
            "provider": "greenhouse", "company_name": "Acme", "board_id": "acme"
        })
        assert response.status_code == 201
        source_id = response.json()["id"]
        assert client.get("/api/v1/discovery-sources").json()[0]["board_id"] == "acme"
        updated = client.patch(
            f"/api/v1/discovery-sources/{source_id}", json={"enabled": False}
        )
        assert updated.status_code == 200
        assert updated.json()["enabled"] is False
        duplicate = client.post("/api/v1/discovery-sources", json={
            "provider": "greenhouse", "company_name": "Acme copy", "board_id": "acme"
        })
        assert duplicate.status_code == 409
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_extract_only_explicit_job_description_emails(db_session):
    from careerdemon.database.models import Company, JobPosting, JobSource
    from careerdemon.services.jobs import normalize_company_name

    company = Company(name="Acme", normalized_name=normalize_company_name("Acme"))
    source = JobSource(
        name="Manual: Acme", source_type="manual", base_url="https://acme.example/jobs"
    )
    db_session.add_all([company, source])
    db_session.flush()
    job = JobPosting(
        company_id=company.id,
        source_id=source.id,
        external_id="1",
        title="AI Engineer",
        canonical_url="https://acme.example/jobs/1",
        status="active",
        raw_payload={},
        description_text=(
            "Hiring contact: Jane Doe, recruiting@acme.example. "
            "Do not guess other contacts."
        ),
    )
    db_session.add(job)
    db_session.commit()

    client = _client(db_session)
    try:
        result = client.post(f"/api/v1/jobs/{job.id}/recruiter-contacts/extract")
        assert result.status_code == 200
        data = result.json()
        assert data["discovered"] == 1
        assert data["contacts"][0]["email"] == "recruiting@acme.example"
        assert data["contacts"][0]["source_url"] == job.canonical_url
        assert data["contacts"][0]["confidence"] == "high"
        again = client.post(f"/api/v1/jobs/{job.id}/recruiter-contacts/extract")
        assert again.json()["discovered"] == 1
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)
