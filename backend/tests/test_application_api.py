"""Tests for candidate application tracking endpoints."""

from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app


def _create_candidate_and_job(client: TestClient) -> tuple[str, str]:
    candidate_response = client.post(
        "/api/v1/candidates",
        json={
            "full_name": "Application Candidate",
            "target_roles": ["Applied AI Engineer"],
            "profile_summary": "Built Python APIs for student projects.",
        },
    )
    assert candidate_response.status_code == 201
    candidate_id = candidate_response.json()["id"]
    skills = client.put(
        f"/api/v1/candidates/{candidate_id}/skills",
        json=[{"name": "Python"}],
    )
    assert skills.status_code == 200

    job_response = client.post(
        "/api/v1/jobs/ingest",
        json={
            "company": {"name": "Application Labs"},
            "source": {
                "name": "Application Labs Manual",
                "source_type": "manual",
                "base_url": "https://applications.example.com/jobs",
            },
            "job": {
                "external_id": "application-job-1",
                "title": "Applied AI Engineer",
                "canonical_url": "https://applications.example.com/jobs/1",
                "country": "India",
                "work_mode": "remote",
            },
        },
    )
    assert job_response.status_code == 201
    return candidate_id, job_response.json()["job"]["id"]


def test_save_application_is_idempotent_and_listable(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            payload = {
                "candidate_id": candidate_id,
                "job_id": job_id,
                "application_url": "https://applications.example.com/apply/1",
                "notes": "Review the role before applying.",
            }

            first = client.post("/api/v1/applications", json=payload)
            assert first.status_code == 201
            application_id = first.json()["id"]
            assert first.json()["status"] == "saved"
            assert first.json()["job"]["id"] == job_id

            duplicate = client.post("/api/v1/applications", json=payload)
            assert duplicate.status_code == 200
            assert duplicate.json()["id"] == application_id

            listed = client.get(f"/api/v1/candidates/{candidate_id}/applications")
            assert listed.status_code == 200
            assert len(listed.json()) == 1
            assert listed.json()[0]["id"] == application_id
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_update_application_status_and_filter_by_status(db_session):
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

            updated = client.patch(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}",
                json={"status": "applied", "notes": "Applied through company portal."},
            )
            assert updated.status_code == 200
            assert updated.json()["status"] == "applied"
            assert updated.json()["notes"] == "Applied through company portal."

            saved = client.get(
                f"/api/v1/candidates/{candidate_id}/applications?status=saved"
            )
            applied = client.get(
                f"/api/v1/candidates/{candidate_id}/applications?status=applied"
            )
            assert saved.status_code == 200
            assert saved.json() == []
            assert applied.status_code == 200
            assert len(applied.json()) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_application_endpoints_validate_candidate_and_job(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            missing_candidate = client.post(
                "/api/v1/applications",
                json={
                    "candidate_id": "00000000-0000-0000-0000-000000000001",
                    "job_id": "00000000-0000-0000-0000-000000000002",
                },
            )
            assert missing_candidate.status_code == 404

            missing_profile = client.get(
                "/api/v1/candidates/00000000-0000-0000-0000-000000000001/applications"
            )
            assert missing_profile.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)



def _resume_draft_payload(candidate_id: str, job_id: str) -> dict:
    return {
        "candidate_id": candidate_id,
        "job_id": job_id,
        "job_title": "Applied AI Engineer",
        "headline": "Applied AI Engineer",
        "summary": "Built Python APIs for student projects.",
        "skills_to_highlight": ["Python"],
        "experience_bullets": [
            {
                "section": "experience",
                "text": "Built Python APIs for student projects.",
                "source_evidence": "Built Python APIs for student projects.",
            }
        ],
        "project_bullets": [],
        "missing_evidence": [],
        "keyword_gaps": [],
        "estimated_word_count": 10,
        "provider": "test",
        "model": "test-model",
        "requires_human_approval": True,
    }


def test_approved_resume_is_saved_to_application_without_changing_master_resume(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            saved = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            assert saved.status_code == 201
            application_id = saved.json()["id"]

            approved = client.post(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/resume/approve",
                json={
                    "approved": True,
                    "draft": _resume_draft_payload(candidate_id, job_id),
                },
            )
            assert approved.status_code == 200
            resume_text = approved.json()["tailored_resume_text"]
            assert "PROFESSIONAL SUMMARY" in resume_text
            assert "Built Python APIs for student projects." in resume_text
            assert approved.json()["status"] == "saved"

            listed = client.get(f"/api/v1/candidates/{candidate_id}/applications")
            assert listed.status_code == 200
            assert listed.json()[0]["tailored_resume_text"] == resume_text

            profile = client.get(f"/api/v1/candidates/{candidate_id}")
            assert profile.status_code == 200
            assert profile.json()["master_resume_text"] is None
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_resume_approval_rejects_draft_that_overflows_a4_page(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            saved = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = saved.json()["id"]
            payload = _resume_draft_payload(candidate_id, job_id)
            payload["summary"] = " ".join(["extraordinarylengthword"] * 300)

            response = client.post(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/resume/approve",
                json={"approved": True, "draft": payload},
            )

            assert response.status_code == 422
            assert "does not fit on one A4 page" in response.json()["detail"]
            application = client.get(
                f"/api/v1/candidates/{candidate_id}/applications"
            ).json()[0]
            assert application["tailored_resume_text"] is None
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_resume_pdf_export_revalidates_current_profile_evidence(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            payload = _resume_draft_payload(candidate_id, job_id)
            payload["experience_bullets"][0]["source_evidence"] = (
                "Led a team of 20 engineers."
            )

            response = client.post(
                f"/api/v1/candidates/{candidate_id}/jobs/{job_id}/resume-pdf",
                json=payload,
            )

            assert response.status_code == 422
            assert "source evidence" in response.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_resume_approval_requires_explicit_true_confirmation(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            saved = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = saved.json()["id"]

            response = client.post(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/resume/approve",
                json={
                    "approved": False,
                    "draft": _resume_draft_payload(candidate_id, job_id),
                },
            )
            assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_resume_approval_rejects_draft_for_another_job(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            saved = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = saved.json()["id"]
            other_job_id = "00000000-0000-0000-0000-000000000099"

            response = client.post(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/resume/approve",
                json={
                    "approved": True,
                    "draft": _resume_draft_payload(candidate_id, other_job_id),
                },
            )
            assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)



def _cover_letter_payload(candidate_id: str, job_id: str) -> dict:
    evidence = "Built Python APIs for student projects."
    return {
        "candidate_id": candidate_id,
        "job_id": job_id,
        "job_title": "Applied AI Engineer",
        "company_name": "Application Labs",
        "subject": "Application for Applied AI Engineer",
        "greeting": "Dear Hiring Team,",
        "paragraphs": [
            {
                "text": (
                    "I have built Python APIs for student projects and am interested "
                    "in applying that experience to this role."
                ),
                "source_evidence": [evidence],
            },
            {
                "text": (
                    "I would welcome the opportunity to discuss how my project experience "
                    "aligns with your engineering needs."
                ),
                "source_evidence": [evidence],
            },
        ],
        "closing": "Thank you for your consideration.",
        "provider": "test",
        "model": "test-model",
        "requires_human_approval": True,
    }


def test_approved_cover_letter_is_saved_to_application(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            saved = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = saved.json()["id"]

            approved = client.post(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/cover-letter/approve",
                json={
                    "approved": True,
                    "draft": _cover_letter_payload(candidate_id, job_id),
                },
            )
            assert approved.status_code == 200
            letter = approved.json()["cover_letter_text"]
            assert "Application for Applied AI Engineer" in letter
            assert "I have built Python APIs for student projects" in letter
            assert approved.json()["status"] == "saved"

            listed = client.get(f"/api/v1/candidates/{candidate_id}/applications")
            assert listed.status_code == 200
            assert listed.json()[0]["cover_letter_text"] == letter
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_cover_letter_approval_rejects_unverified_evidence(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            saved = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = saved.json()["id"]
            payload = _cover_letter_payload(candidate_id, job_id)
            payload["paragraphs"][0]["source_evidence"] = ["Led a team of 20 engineers."]

            response = client.post(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/cover-letter/approve",
                json={"approved": True, "draft": payload},
            )
            assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_cover_letter_approval_requires_explicit_true_confirmation(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            saved = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = saved.json()["id"]

            response = client.post(
                f"/api/v1/candidates/{candidate_id}/applications/{application_id}/cover-letter/approve",
                json={
                    "approved": False,
                    "draft": _cover_letter_payload(candidate_id, job_id),
                },
            )
            assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
