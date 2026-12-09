"""Tests for deterministic candidate-to-job matching."""

from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app


def test_candidate_job_matches_include_score_and_explanations(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate = client.post(
                "/api/v1/candidates",
                json={
                    "full_name": "Matching Candidate",
                    "target_roles": ["Applied AI Engineer"],
                    "preferred_countries": ["India"],
                    "preferred_work_modes": ["remote"],
                },
            )
            assert candidate.status_code == 201
            candidate_id = candidate.json()["id"]

            skills = client.put(
                f"/api/v1/candidates/{candidate_id}/skills",
                json=[{"name": "Python"}, {"name": "FastAPI"}, {"name": "LangGraph"}],
            )
            assert skills.status_code == 200

            job = client.post(
                "/api/v1/jobs/ingest",
                json={
                    "company": {"name": "Match Labs"},
                    "source": {
                        "name": "Match Labs Manual",
                        "source_type": "manual",
                        "base_url": "https://example.com/jobs",
                    },
                    "job": {
                        "external_id": "match-1",
                        "title": "Applied AI Engineer",
                        "description_text": (
                            "About us: Python is used across our company. "
                            "Requirements: Python and FastAPI experience."
                        ),
                        "canonical_url": "https://example.com/jobs/match-1",
                        "country": "India",
                        "work_mode": "remote",
                    },
                },
            )
            assert job.status_code == 201

            senior_job = client.post(
                "/api/v1/jobs/ingest",
                json={
                    "company": {"name": "Senior Labs"},
                    "source": {
                        "name": "Senior Labs Manual",
                        "source_type": "manual",
                        "base_url": "https://senior.example.com/jobs",
                    },
                    "job": {
                        "external_id": "senior-1",
                        "title": "Senior Applied AI Engineer",
                        "description_text": "Requirements: Python.",
                        "canonical_url": "https://senior.example.com/jobs/1",
                        "country": "India",
                        "work_mode": "remote",
                        "experience_min_years": 5,
                    },
                },
            )
            assert senior_job.status_code == 201

            over_experience_job = client.post(
                "/api/v1/jobs/ingest",
                json={
                    "company": {"name": "Experienced Labs"},
                    "source": {
                        "name": "Experienced Labs Manual",
                        "source_type": "manual",
                        "base_url": "https://experienced.example.com/jobs",
                    },
                    "job": {
                        "external_id": "experienced-1",
                        "title": "Applied AI Engineer",
                        "description_text": "Requirements: Python.",
                        "canonical_url": "https://experienced.example.com/jobs/1",
                        "country": "India",
                        "work_mode": "remote",
                        "experience_min_years": 3,
                        "experience_max_years": 5,
                    },
                },
            )
            assert over_experience_job.status_code == 201

            response = client.get(f"/api/v1/candidates/{candidate_id}/matches")
            assert response.status_code == 200
            body = response.json()
            assert body["candidate_id"] == candidate_id
            assert len(body["matches"]) == 1
            match = body["matches"][0]
            assert match["job"]["external_id"] == "match-1"
            assert match["match_score"] == 87
            assert match["matched_roles"] == ["Applied AI Engineer"]
            assert set(match["matched_skills"]) == {"Python", "FastAPI"}
            assert any("Country matches" in reason for reason in match["reasons"])
            assert any("Work mode matches" in reason for reason in match["reasons"])
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_generic_company_description_does_not_create_skill_match(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate = client.post(
                "/api/v1/candidates",
                json={
                    "full_name": "Skill Evidence Candidate",
                    "target_roles": ["Applied AI Engineer"],
                    "preferred_countries": ["India"],
                    "preferred_work_modes": ["remote"],
                },
            )
            candidate_id = candidate.json()["id"]
            client.put(
                f"/api/v1/candidates/{candidate_id}/skills",
                json=[{"name": "Python"}, {"name": "FastAPI"}],
            )
            client.post(
                "/api/v1/jobs/ingest",
                json={
                    "company": {"name": "Boilerplate Labs"},
                    "source": {
                        "name": "Boilerplate Labs Manual",
                        "source_type": "manual",
                        "base_url": "https://boilerplate.example.com/jobs",
                    },
                    "job": {
                        "external_id": "boilerplate-1",
                        "title": "Applied AI Engineer",
                        "description_text": (
                            "Our company uses Python and FastAPI across many teams."
                        ),
                        "canonical_url": "https://boilerplate.example.com/jobs/1",
                        "country": "India",
                        "work_mode": "remote",
                    },
                },
            )

            response = client.get(f"/api/v1/candidates/{candidate_id}/matches")
            assert response.status_code == 200
            assert response.json()["matches"][0]["matched_skills"] == []
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_candidate_job_matches_return_404_for_unknown_candidate(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/candidates/00000000-0000-0000-0000-000000000001/matches"
            )
            assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
