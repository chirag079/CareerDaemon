"""Integration tests for the append-only application status history API."""

from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app
from test_application_api import _create_candidate_and_job


def test_application_status_history_records_initial_and_changed_statuses(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            created = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            assert created.status_code == 201
            application_id = created.json()["id"]

            changed = client.patch(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}",
                json={"status": "applied", "notes": "Submitted on company website."},
            )
            assert changed.status_code == 200

            history = client.get(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/history"
            )
            assert history.status_code == 200
            assert [(item["from_status"], item["to_status"]) for item in history.json()] == [
                (None, "saved"),
                ("saved", "applied"),
            ]
            assert history.json()[1]["note"] == "Submitted on company website."
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_repeating_same_status_does_not_create_duplicate_history(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            created = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = created.json()["id"]
            for _ in range(2):
                response = client.patch(
                    f"/api/v1/candidates/{candidate_id}/applications/{application_id}",
                    json={"status": "saved"},
                )
                assert response.status_code == 200
            history = client.get(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/history"
            )
            assert len(history.json()) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_application_history_is_scoped_to_candidate(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            created = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = created.json()["id"]
            response = client.get(
                f"/api/v1/candidates/00000000-0000-0000-0000-000000000001/"
                f"applications/{application_id}/history"
            )
            assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
