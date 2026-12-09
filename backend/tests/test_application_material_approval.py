"""Tests for explicit approval and persistence of application materials."""

from uuid import uuid4

from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app


def _candidate_job_and_application(client: TestClient) -> tuple[str, str, str]:
    candidate = client.post(
        "/api/v1/candidates",
        json={
            "full_name": "Approval Candidate",
            "profile_summary": "Built Python APIs for student projects.",
            "target_roles": ["Applied AI Engineer"],
        },
    )
    assert candidate.status_code == 201
    candidate_id = candidate.json()["id"]

    job = client.post(
        "/api/v1/jobs/ingest",
        json={
            "company": {"name": "Approval Labs"},
            "source": {
                "name": "Approval Labs Manual",
                "source_type": "manual",
                "base_url": "https://approval.example.com/jobs",
            },
            "job": {
                "external_id": "approval-job-1",
                "title": "Applied AI Engineer",
                "canonical_url": "https://approval.example.com/jobs/1",
                "country": "India",
                "work_mode": "remote",
            },
        },
    )
    assert job.status_code == 201
    job_id = job.json()["job"]["id"]

    application = client.post(
        "/api/v1/applications",
        json={"candidate_id": candidate_id, "job_id": job_id},
    )
    assert application.status_code == 201
    return candidate_id, job_id, application.json()["id"]


def test_application_answer_requires_explicit_approval_and_is_persisted(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id, application_id = _candidate_job_and_application(client)
            draft = {
                "candidate_id": candidate_id,
                "job_id": job_id,
                "question": "Describe your relevant experience.",
                "answer": "I have built Python APIs for student projects.",
                "source_evidence": ["Built Python APIs for student projects."],
                "missing_evidence": [],
                "provider": "test",
                "model": "test-model",
                "requires_human_approval": True,
            }
            endpoint = (
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}"
                "/application-answer/approve"
            )
            rejected = client.post(endpoint, json={"approved": False, "draft": draft})
            assert rejected.status_code == 422

            approved = client.post(endpoint, json={"approved": True, "draft": draft})
            assert approved.status_code == 200
            assert approved.json()["material_type"] == "application_answer"
            assert approved.json()["content"]["answer"] == draft["answer"]

            listed = client.get(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/materials"
            )
            assert listed.status_code == 200
            assert len(listed.json()) == 1
            assert listed.json()[0]["content"]["question"] == draft["question"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_recruiter_message_approval_revalidates_profile_evidence(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id, application_id = _candidate_job_and_application(client)
            endpoint = (
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}"
                "/recruiter-message/approve"
            )
            draft = {
                "candidate_id": candidate_id,
                "job_id": job_id,
                "channel": "linkedin",
                "subject": None,
                "message": "I led a team of 20 engineers and would love to connect.",
                "source_evidence": ["Led a team of 20 engineers."],
                "provider": "test",
                "model": "test-model",
                "requires_human_approval": True,
            }
            mismatched_job = {**draft, "job_id": str(uuid4())}
            mismatch_response = client.post(
                endpoint, json={"approved": True, "draft": mismatched_job}
            )
            assert mismatch_response.status_code == 422
            assert "does not belong to this candidate" in mismatch_response.json()["detail"]

            response = client.post(endpoint, json={"approved": True, "draft": draft})
            assert response.status_code == 422
            assert "not found in the approved candidate profile" in response.json()["detail"]

            draft["message"] = "I have built Python APIs for student projects."
            draft["source_evidence"] = ["Built Python APIs for student projects."]
            approved = client.post(endpoint, json={"approved": True, "draft": draft})
            assert approved.status_code == 200
            assert approved.json()["material_type"] == "recruiter_message"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_materials_are_scoped_to_the_application_candidate(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, _, application_id = _candidate_job_and_application(client)
            other_candidate = client.post(
                "/api/v1/candidates",
                json={"full_name": "Other Candidate"},
            ).json()["id"]
            response = client.get(
                f"/api/v1/candidates/{other_candidate}/applications/{application_id}/materials"
            )
            assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
