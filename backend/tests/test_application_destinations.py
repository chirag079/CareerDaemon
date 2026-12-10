"""Tests for safe employer/ATS application destination management."""
from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app
from careerdemon.services.application_destination import (
    classify_application_destination,
    normalize_application_url,
)


def _client(db_session):
    def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def _create_candidate_and_job(client: TestClient, application_url: str | None = None):
    candidate = client.post(
        "/api/v1/candidates",
        json={"full_name": "Destination Candidate", "target_roles": ["Applied AI Engineer"]},
    )
    assert candidate.status_code == 201, candidate.text
    candidate_id = candidate.json()["id"]
    job = client.post(
        "/api/v1/jobs/ingest",
        json={
            "company": {"name": "Destination Labs"},
            "source": {
                "name": "Destination Manual",
                "source_type": "manual",
                "base_url": "https://www.linkedin.com",
            },
            "job": {
                "title": "Applied AI Engineer",
                "canonical_url": "https://www.linkedin.com/jobs/view/123",
                "application_url": application_url,
                "raw_payload": {"external_application_url": application_url},
            },
        },
    )
    assert job.status_code == 201, job.text
    return candidate_id, job.json()["job"]


def test_manual_destination_is_typed_and_used_when_saving_application(db_session):
    client = _client(db_session)
    try:
        candidate_id, job = _create_candidate_and_job(
            client, "https://boards.greenhouse.io/acme/jobs/123/apply"
        )
        assert job["application_url"] == "https://boards.greenhouse.io/acme/jobs/123/apply"
        assert job["application_provider"] == "greenhouse"
        assert job["application_destination_type"] == "recognized_ats"
        saved = client.post(
            "/api/v1/applications",
            json={"candidate_id": candidate_id, "job_id": job["id"]},
        )
        assert saved.status_code == 201, saved.text
        assert saved.json()["application_url"] == job["application_url"]
        assert saved.json()["job"]["canonical_url"] == job["canonical_url"]
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_destination_update_refreshes_shared_link_but_preserves_custom_override(db_session):
    client = _client(db_session)
    try:
        candidate_id, job = _create_candidate_and_job(client)
        saved = client.post(
            "/api/v1/applications", json={"candidate_id": candidate_id, "job_id": job["id"]}
        )
        assert saved.status_code == 201, saved.text
        application_id = saved.json()["id"]
        first = client.post(
            f"/api/v1/jobs/{job['id']}/application-destination",
            json={"application_url": "https://jobs.lever.co/acme/123"},
        )
        assert first.status_code == 200, first.text
        assert first.json()["application_provider"] == "lever"
        assert first.json()["application_destination_type"] == "recognized_ats"
        assert first.json()["applications_updated"] == 1
        listed = client.get(f"/api/v1/candidates/{candidate_id}/applications")
        assert listed.json()[0]["application_url"] == "https://jobs.lever.co/acme/123"

        custom = "https://careers.custom.example/apply/123"
        patched = client.patch(
            f"/api/v1/candidates/{candidate_id}/applications/{application_id}",
            json={"application_url": custom},
        )
        assert patched.status_code == 200, patched.text
        second = client.post(
            f"/api/v1/jobs/{job['id']}/application-destination",
            json={"application_url": "https://acme.wd5.myworkdayjobs.com/en-US/careers"},
        )
        assert second.status_code == 200, second.text
        assert second.json()["application_provider"] == "workday"
        assert second.json()["applications_updated"] == 0
        listed = client.get(f"/api/v1/candidates/{candidate_id}/applications")
        assert listed.json()[0]["application_url"] == custom
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_unknown_destination_is_manual_review_not_verified(db_session):
    client = _client(db_session)
    try:
        _, job = _create_candidate_and_job(client)
        response = client.post(
            f"/api/v1/jobs/{job['id']}/application-destination",
            json={"application_url": "https://careers.example-company.com/apply/1"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["application_provider"] is None
        assert response.json()["application_destination_type"] == "external_site"
        assert "not fetched" in response.json()["note"]
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_application_destination_rejects_private_or_credential_urls():
    for value in (
        "http://127.0.0.1:8000/apply",
        "http://localhost/apply",
        "https://user:pass@jobs.lever.co/acme/1",
        "http://192.168.1.5/apply",
    ):
        try:
            normalize_application_url(value)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Unsafe destination was accepted: {value}")


def test_provider_domain_classification_is_informational():
    assert classify_application_destination(
        "https://acme.wd5.myworkdayjobs.com/jobs"
    ) == {
        "application_provider": "workday",
        "application_destination_type": "recognized_ats",
    }
    assert classify_application_destination(None) == {
        "application_provider": None,
        "application_destination_type": "not_provided",
    }
