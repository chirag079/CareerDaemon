"""Tests for the explicit resume review and apply workflow."""

from uuid import uuid4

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


def test_apply_resume_review_persists_structured_sections_and_preserves_unapproved_sections(
    db_session,
):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "Structured Review Candidate"},
            )
            candidate_id = created.json()["id"]
            first = client.post(
                f"/api/v1/candidates/{candidate_id}/resume/apply",
                json={
                    "experience": [
                        {
                            "company": "Example Labs",
                            "title": "Software Intern",
                            "start_date": "2025-05",
                            "end_date": "2025-08",
                            "responsibilities": ["Built an internal dashboard"],
                            "evidence": "Software Intern at Example Labs",
                        }
                    ],
                    "education": [
                        {
                            "institution": "NSUT",
                            "qualification": "B.Tech",
                            "field_of_study": "Information Technology",
                            "graduation_date": "2026",
                            "evidence": "B.Tech Information Technology, NSUT",
                        }
                    ],
                    "projects": [
                        {
                            "name": "CareerDaemon",
                            "description": "AI-powered job search assistant",
                            "technologies": ["Python", "FastAPI"],
                            "evidence": "CareerDaemon built with Python and FastAPI",
                        }
                    ],
                },
            )
            assert first.status_code == 200
            body = first.json()
            assert body["experience"][0]["company"] == "Example Labs"
            assert body["education"][0]["institution"] == "NSUT"
            assert body["projects"][0]["name"] == "CareerDaemon"

            # Approving only education must not erase experience or projects.
            second = client.post(
                f"/api/v1/candidates/{candidate_id}/resume/apply",
                json={
                    "education": [
                        {
                            "institution": "NSUT",
                            "qualification": "B.Tech",
                            "field_of_study": "Information Technology",
                            "graduation_date": "2026",
                            "evidence": "B.Tech Information Technology, NSUT",
                        },
                        {
                            "institution": "Online Academy",
                            "qualification": "Certificate",
                            "field_of_study": "Applied AI",
                            "graduation_date": "2025",
                            "evidence": "Applied AI certificate, Online Academy",
                        },
                    ]
                },
            )
            assert second.status_code == 200
            final = second.json()
            assert len(final["experience"]) == 1
            assert len(final["education"]) == 2
            assert len(final["projects"]) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_resume_review_accepts_empty_section_to_explicitly_clear_it(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/candidates",
                json={"full_name": "Clear Section Candidate"},
            )
            candidate_id = created.json()["id"]
            applied = client.post(
                f"/api/v1/candidates/{candidate_id}/resume/apply",
                json={"projects": []},
            )
            assert applied.status_code == 200
            assert applied.json()["projects"] == []
    finally:
        app.dependency_overrides.pop(get_db, None)
