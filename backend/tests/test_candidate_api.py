"""API tests for candidate profile and skill management."""

from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app


def test_candidate_profile_crud_and_skill_replacement(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={
                    "full_name": "  Test Candidate  ",
                    "email": "TEST@example.com",
                    "target_roles": ["Applied AI Engineer", "FDE"],
                    "preferred_countries": ["India"],
                    "preferred_work_modes": ["remote", "hybrid"],
                },
            )
            assert created.status_code == 201
            profile = created.json()
            candidate_id = profile["id"]
            assert profile["full_name"] == "Test Candidate"
            assert profile["email"] == "test@example.com"
            assert profile["skills"] == []

            skills_response = client.put(
                f"/api/v1/candidates/{candidate_id}/skills",
                json=[
                    {
                        "name": "Python",
                        "proficiency_level": "intermediate",
                        "years_experience": 1.5,
                    },
                    {
                        "name": "FastAPI",
                        "proficiency_level": "beginner",
                        "years_experience": 0.5,
                    },
                ],
            )
            assert skills_response.status_code == 200
            assert {item["name"] for item in skills_response.json()["skills"]} == {
                "Python",
                "FastAPI",
            }

            repeated_skills = client.put(
                f"/api/v1/candidates/{candidate_id}/skills",
                json=[
                    {
                        "name": "Python",
                        "proficiency_level": "advanced",
                        "years_experience": 2,
                    },
                    {
                        "name": "FastAPI",
                        "proficiency_level": "intermediate",
                        "years_experience": 1,
                    },
                ],
            )
            assert repeated_skills.status_code == 200
            python_skill = next(
                item for item in repeated_skills.json()["skills"] if item["name"] == "Python"
            )
            assert python_skill["proficiency_level"] == "advanced"

            reduced_skills = client.put(
                f"/api/v1/candidates/{candidate_id}/skills",
                json=[{"name": "Python", "proficiency_level": "advanced"}],
            )
            assert reduced_skills.status_code == 200
            assert [item["name"] for item in reduced_skills.json()["skills"]] == ["Python"]

            cleared_skills = client.put(
                f"/api/v1/candidates/{candidate_id}/skills",
                json=[],
            )
            assert cleared_skills.status_code == 200
            assert cleared_skills.json()["skills"] == []

            updated = client.patch(
                f"/api/v1/candidates/{candidate_id}",
                json={
                    "headline": "Entry-level Applied AI Engineer",
                    "preferred_work_modes": ["remote"],
                },
            )
            assert updated.status_code == 200
            assert updated.json()["headline"] == "Entry-level Applied AI Engineer"
            assert updated.json()["preferred_work_modes"] == ["remote"]
            assert updated.json()["skills"] == []

            fetched = client.get(f"/api/v1/candidates/{candidate_id}")
            assert fetched.status_code == 200
            assert fetched.json()["email"] == "test@example.com"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_candidate_profile_rejects_duplicate_email(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            payload = {"full_name": "First Candidate", "email": "same@example.com"}
            assert client.post("/api/v1/candidates", json=payload).status_code == 201
            duplicate = client.post(
                "/api/v1/candidates",
                json={"full_name": "Second Candidate", "email": "SAME@example.com"},
            )
            assert duplicate.status_code == 409
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_candidate_skill_replacement_rejects_duplicate_names(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "Skill Test Candidate"},
            )
            candidate_id = created.json()["id"]
            response = client.put(
                f"/api/v1/candidates/{candidate_id}/skills",
                json=[{"name": "Python"}, {"name": " python "}],
            )
            assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
