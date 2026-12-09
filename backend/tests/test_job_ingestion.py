"""Tests for normalized job ingestion and discovery APIs."""

from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app


def _payload(**job_overrides):
    job = {
        "external_id": "gh-123",
        "title": "  Applied AI Engineer  ",
        "description_text": "Build production AI systems.",
        "canonical_url": "https://Jobs.Example.com/roles/123/?utm_source=feed#apply",
        "location": "Bengaluru, India",
        "country": "India",
        "work_mode": "hybrid",
        "employment_type": "full-time",
        "experience_min_years": 0,
        "experience_max_years": 2,
        "salary_min": 800000,
        "salary_max": 1200000,
        "salary_currency": "inr",
        "raw_payload": {"provider": "greenhouse"},
    }
    job.update(job_overrides)
    return {
        "company": {
            "name": "  Example   Technologies ",
            "website_url": "https://example.com",
        },
        "source": {
            "name": "Example Greenhouse",
            "source_type": "greenhouse",
            "base_url": "https://boards.greenhouse.io/example",
        },
        "job": job,
    }


def test_job_ingestion_creates_and_deduplicates_by_canonical_url(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            first = client.post("/api/v1/jobs/ingest", json=_payload())
            assert first.status_code == 201
            first_result = first.json()
            assert first_result["created"] is True
            assert first_result["job"]["title"] == "Applied AI Engineer"
            assert first_result["job"]["canonical_url"] == (
                "https://jobs.example.com/roles/123?utm_source=feed"
            )
            job_id = first_result["job"]["id"]

            duplicate_payload = _payload(
                title="Applied AI Engineer - Updated",
                canonical_url="https://jobs.example.com/roles/123?utm_source=feed#details",
            )
            duplicate = client.post("/api/v1/jobs/ingest", json=duplicate_payload)
            assert duplicate.status_code == 200
            assert duplicate.json()["created"] is False
            assert duplicate.json()["job"]["id"] == job_id
            assert duplicate.json()["job"]["title"] == "Applied AI Engineer - Updated"

            listed = client.get("/api/v1/jobs", params={"country": "India", "work_mode": "hybrid"})
            assert listed.status_code == 200
            assert len(listed.json()) == 1
            assert listed.json()[0]["id"] == job_id
            assert listed.json()[0]["company_name"] == "Example Technologies"
            assert listed.json()[0]["source_name"] == "Example Greenhouse"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_job_ingestion_rejects_invalid_url_and_experience_range(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            invalid_url = client.post(
                "/api/v1/jobs/ingest",
                json=_payload(canonical_url="javascript:alert(1)"),
            )
            assert invalid_url.status_code == 422

            invalid_range = client.post(
                "/api/v1/jobs/ingest",
                json=_payload(experience_min_years=3, experience_max_years=1),
            )
            assert invalid_range.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_job_ingestion_rejects_reusing_source_name_for_another_type(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            assert client.post("/api/v1/jobs/ingest", json=_payload()).status_code == 201
            changed_source = _payload()
            changed_source["source"]["source_type"] = "lever"
            changed_source["job"]["canonical_url"] = "https://jobs.example.com/roles/456"
            changed_source["job"]["external_id"] = "lv-456"
            response = client.post("/api/v1/jobs/ingest", json=changed_source)
            assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_job_discovery_filters_by_role_keyword_experience_and_sorting(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            junior = _payload(
                external_id="junior-1",
                title="Applied AI Engineer",
                description_text="Python, FastAPI and RAG",
                canonical_url="https://jobs.example.com/junior",
                experience_min_years=0,
                experience_max_years=2,
                posted_at="2026-12-08T10:00:00Z",
            )
            senior = _payload(
                external_id="senior-1",
                title="Senior Backend Engineer",
                description_text="Python distributed systems",
                canonical_url="https://jobs.example.com/senior",
                experience_min_years=5,
                experience_max_years=8,
                posted_at="2026-12-09T10:00:00Z",
            )
            unknown = _payload(
                external_id="unknown-1",
                title="Graduate Software Engineer",
                description_text="Java and SQL",
                canonical_url="https://jobs.example.com/graduate",
                experience_min_years=None,
                experience_max_years=None,
                posted_at="2026-12-07T10:00:00Z",
            )
            for payload in (junior, senior, unknown):
                assert client.post("/api/v1/jobs/ingest", json=payload).status_code == 201

            role_results = client.get(
                "/api/v1/jobs",
                params={"role": "Applied AI", "max_experience_years": 2},
            )
            assert role_results.status_code == 200
            assert [job["title"] for job in role_results.json()] == [
                "Applied AI Engineer"
            ]

            keyword_results = client.get(
                "/api/v1/jobs",
                params={"keyword": "RAG"},
            )
            assert keyword_results.status_code == 200
            assert [job["title"] for job in keyword_results.json()] == [
                "Applied AI Engineer"
            ]

            experience_results = client.get(
                "/api/v1/jobs",
                params={"max_experience_years": 2},
            )
            assert experience_results.status_code == 200
            assert {job["title"] for job in experience_results.json()} == {
                "Applied AI Engineer",
                "Graduate Software Engineer",
            }

            sorted_results = client.get("/api/v1/jobs")
            assert [job["title"] for job in sorted_results.json()] == [
                "Senior Backend Engineer",
                "Applied AI Engineer",
                "Graduate Software Engineer",
            ]
    finally:
        app.dependency_overrides.pop(get_db, None)
