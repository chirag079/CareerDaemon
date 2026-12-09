"""Tests for the explicit resume review and apply workflow."""

from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app


def test_apply_resume_review_updates_only_approved_fields_and_merges_skills(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "Review Candidate", "profile_summary": "Existing summary"},
            )
            candidate_id = created.json()["id"]
            seeded = client.put(
                f"/api/v1/candidates/{candidate_id}/skills",
                json=[
                    {"name": "Python", "proficiency_level": "Intermediate", "years_experience": 2},
                    {"name": "SQL", "proficiency_level": "Beginner", "years_experience": 1},
                ],
            )
            assert seeded.status_code == 200

            applied = client.post(
                f"/api/v1/candidates/{candidate_id}/resume/apply",
                json={
                    "profile_summary": "Reviewed AI engineer summary",
                    "skills": [
                        {"name": "Python", "proficiency_level": "Advanced"},
                        {"name": "FastAPI", "proficiency_level": "Intermediate"},
                    ],
                },
            )

            assert applied.status_code == 200
            body = applied.json()
            assert body["profile_summary"] == "Reviewed AI engineer summary"
            skills = {item["name"]: item for item in body["skills"]}
            assert set(skills) == {"Python", "SQL", "FastAPI"}
            assert skills["Python"]["proficiency_level"] == "Advanced"
            assert skills["Python"]["years_experience"] == "2.0"
            assert skills["SQL"]["proficiency_level"] == "Beginner"
            assert skills["FastAPI"]["proficiency_level"] == "Intermediate"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_apply_resume_review_requires_at_least_one_approved_field(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "Empty Review Candidate"},
            )
            response = client.post(
                f"/api/v1/candidates/{created.json()['id']}/resume/apply",
                json={},
            )
            assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_apply_resume_review_rejects_unknown_candidate(db_session):
    from uuid import uuid4

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/candidates/{uuid4()}/resume/apply",
                json={"profile_summary": "Approved summary"},
            )
            assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
