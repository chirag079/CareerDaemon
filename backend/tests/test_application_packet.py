"""Integration tests for the LangGraph application packet workflow."""

from fastapi.testclient import TestClient

from careerdemon.database.session import get_db
from careerdemon.main import app
from careerdemon.schemas.cover_letter import CoverLetterDraft, CoverLetterParagraph
from careerdemon.schemas.resume_tailoring import ResumeTailoringDraft, TailoredResumeBullet


def _create_candidate_and_job(
    client: TestClient,
    target_role: str = "Applied AI Engineer",
    with_skills: bool = True,
):
    candidate = client.post(
        "/api/v1/candidates",
        json={
            "full_name": "Packet Candidate",
            "email": "packet@example.com",
            "target_roles": [target_role],
            "preferred_countries": ["India"],
            "preferred_work_modes": ["remote"],
            "profile_summary": "Built Python APIs for student projects.",
        },
    )
    assert candidate.status_code == 201
    candidate_id = candidate.json()["id"]
    if with_skills:
        skills = client.put(
            f"/api/v1/candidates/{candidate_id}/skills",
            json=[{"name": "Python"}],
        )
        assert skills.status_code == 200
    job = client.post(
        "/api/v1/jobs/ingest",
        json={
            "company": {"name": "Packet Labs"},
            "source": {
                "name": "Packet Labs Manual",
                "source_type": "manual",
                "base_url": "https://packet.example.com/jobs",
            },
            "job": {
                "external_id": "packet-job-1",
                "title": "Applied AI Engineer",
                "description_text": "Requirements: Python and API development.",
                "canonical_url": "https://packet.example.com/jobs/1",
                "country": "India",
                "work_mode": "remote",
            },
        },
    )
    assert job.status_code == 201
    return candidate_id, job.json()["job"]["id"]


def _resume_draft(candidate_id: str, job_id: str) -> ResumeTailoringDraft:
    evidence = "Built Python APIs for student projects."
    return ResumeTailoringDraft(
        candidate_id=candidate_id,
        job_id=job_id,
        job_title="Applied AI Engineer",
        headline="Applied AI Engineer",
        summary=evidence,
        skills_to_highlight=["Python"],
        experience_bullets=[
            TailoredResumeBullet(
                section="experience", text=evidence, source_evidence=evidence
            )
        ],
        project_bullets=[],
        missing_evidence=[],
        keyword_gaps=[],
        estimated_word_count=12,
        provider="test",
        model="test-model",
        requires_human_approval=True,
    )


def _cover_letter_draft(candidate_id: str, job_id: str) -> CoverLetterDraft:
    evidence = "Built Python APIs for student projects."
    return CoverLetterDraft(
        candidate_id=candidate_id,
        job_id=job_id,
        job_title="Applied AI Engineer",
        company_name="Packet Labs",
        subject="Application for Applied AI Engineer",
        greeting="Dear Hiring Team,",
        paragraphs=[
            CoverLetterParagraph(
                text="I have built Python APIs for student projects.",
                source_evidence=[evidence],
            ),
            CoverLetterParagraph(
                text="I would welcome a conversation about this role.",
                source_evidence=[evidence],
            ),
        ],
        closing="Thank you for your consideration.",
        provider="test",
        model="test-model",
        requires_human_approval=True,
    )


def _override_database(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db


def test_packet_workflow_generates_both_drafts_without_saving(db_session, monkeypatch):
    from careerdemon.services import application_packet

    async def fake_resume(*args):
        return _resume_draft(args[1].id, args[2].id)

    async def fake_cover_letter(*args):
        return _cover_letter_draft(args[1].id, args[2].id)

    monkeypatch.setattr(application_packet, "tailor_resume", fake_resume)
    monkeypatch.setattr(application_packet, "generate_cover_letter", fake_cover_letter)
    _override_database(db_session)
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            response = client.post(
                f"/api/v1/candidates/{candidate_id}/jobs/{job_id}/application-packet"
            )
            assert response.status_code == 200
            body = response.json()
            assert body["status"] == "ready"
            assert body["match_score"] >= 20
            assert body["resume_draft"]["candidate_id"] == candidate_id
            assert body["cover_letter_draft"]["job_id"] == job_id
            assert body["requires_human_approval"] is True
            assert body["errors"] == []
            applications = client.get(
                f"/api/v1/candidates/{candidate_id}/applications"
            )
            assert applications.status_code == 200
            assert applications.json() == []
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_packet_workflow_skips_generation_for_unmatched_job(db_session, monkeypatch):
    from careerdemon.services import application_packet

    async def unexpected_generation(*args):
        raise AssertionError("Generation must not run for an unmatched job.")

    monkeypatch.setattr(application_packet, "tailor_resume", unexpected_generation)
    monkeypatch.setattr(
        application_packet, "generate_cover_letter", unexpected_generation
    )
    _override_database(db_session)
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(
                client, target_role="Data Analyst", with_skills=False
            )
            updated = client.patch(
                f"/api/v1/candidates/{candidate_id}",
                json={"preferred_countries": [], "preferred_work_modes": []},
            )
            assert updated.status_code == 200
            response = client.post(
                f"/api/v1/candidates/{candidate_id}/jobs/{job_id}/application-packet"
            )
            assert response.status_code == 200
            body = response.json()
            assert body["status"] == "not_matched"
            assert body["resume_draft"] is None
            assert body["cover_letter_draft"] is None
            assert body["match_score"] is None
            assert body["errors"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_packet_workflow_returns_partial_failure_without_saving(db_session, monkeypatch):
    from careerdemon.services import application_packet

    async def failed_resume(*args):
        raise RuntimeError("Resume model unavailable")

    async def fake_cover_letter(*args):
        return _cover_letter_draft(args[1].id, args[2].id)

    monkeypatch.setattr(application_packet, "tailor_resume", failed_resume)
    monkeypatch.setattr(application_packet, "generate_cover_letter", fake_cover_letter)
    _override_database(db_session)
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            response = client.post(
                f"/api/v1/candidates/{candidate_id}/jobs/{job_id}/application-packet"
            )
            assert response.status_code == 200
            body = response.json()
            assert body["status"] == "incomplete"
            assert body["resume_draft"] is None
            assert body["cover_letter_draft"] is not None
            assert any("Resume:" in error for error in body["errors"])
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_packet_approval_saves_both_documents_atomically(db_session):
    _override_database(db_session)
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            application = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            assert application.status_code == 201
            application_id = application.json()["id"]
            response = client.post(
                (
                    f"/api/v1/candidates/{candidate_id}/applications/"
                    f"{application_id}/packet/approve"
                ),
                json={
                    "approved": True,
                    "resume_draft": _resume_draft(candidate_id, job_id).model_dump(
                        mode="json"
                    ),
                    "cover_letter_draft": _cover_letter_draft(
                        candidate_id, job_id
                    ).model_dump(mode="json"),
                },
            )
            assert response.status_code == 200
            body = response.json()
            assert "PROFESSIONAL SUMMARY" in body["tailored_resume_text"]
            assert "Application for Applied AI Engineer" in body["cover_letter_text"]
            assert body["status"] == "saved"
            listed = client.get(
                f"/api/v1/candidates/{candidate_id}/applications"
            )
            assert listed.json()[0]["tailored_resume_text"] == body["tailored_resume_text"]
            assert listed.json()[0]["cover_letter_text"] == body["cover_letter_text"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_packet_approval_rejects_unverified_evidence_without_partial_save(db_session):
    _override_database(db_session)
    try:
        with TestClient(app) as client:
            candidate_id, job_id = _create_candidate_and_job(client)
            application = client.post(
                "/api/v1/applications",
                json={"candidate_id": candidate_id, "job_id": job_id},
            )
            application_id = application.json()["id"]
            resume = _resume_draft(candidate_id, job_id)
            resume.experience_bullets[0].source_evidence = "Invented achievement."
            response = client.post(
                (
                    f"/api/v1/candidates/{candidate_id}/applications/"
                    f"{application_id}/packet/approve"
                ),
                json={
                    "approved": True,
                    "resume_draft": resume.model_dump(mode="json"),
                    "cover_letter_draft": _cover_letter_draft(
                        candidate_id, job_id
                    ).model_dump(mode="json"),
                },
            )
            assert response.status_code == 422
            listed = client.get(
                f"/api/v1/candidates/{candidate_id}/applications"
            )
            assert listed.json()[0]["tailored_resume_text"] is None
            assert listed.json()[0]["cover_letter_text"] is None
    finally:
        app.dependency_overrides.pop(get_db, None)
