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
            assert len(body["excluded_jobs"]) == 2
            assert any(
                "Minimum experience exceeds 2 years" in reason
                for item in body["excluded_jobs"]
                for reason in item["exclusion_reasons"]
            )
            match = body["matches"][0]
            assert match["job"]["external_id"] == "match-1"
            assert match["match_score"] == 87
            assert match["match_explanation"].startswith("87/100:")
            assert any(
                reason == "Experience: Experience requirement not stated"
                for reason in match["reasons"]
            )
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


def test_entry_level_minimum_is_not_rejected_by_larger_maximum(db_session):
    """A 0–3 year range remains reviewable because the minimum is entry-level."""
    from careerdemon.services.matching import get_candidate_job_matches
    from careerdemon.database.models import CandidateProfile, Company, JobPosting, JobSource
    from careerdemon.services.jobs import normalize_company_name

    candidate = CandidateProfile(
        full_name="Range Candidate",
        target_roles=["Applied AI Engineer"],
        preferred_countries=["India"],
        preferred_work_modes=["remote"],
    )
    company = Company(name="Range Labs", normalized_name=normalize_company_name("Range Labs"))
    source = JobSource(
        name="Range Labs Manual",
        source_type="manual",
        base_url="https://range.example/jobs",
    )
    db_session.add_all([candidate, company, source])
    db_session.flush()
    job = JobPosting(
        company_id=company.id,
        source_id=source.id,
        external_id="range-1",
        title="Applied AI Engineer",
        canonical_url="https://range.example/jobs/1",
        country="India",
        work_mode="remote",
        experience_min_years=0,
        experience_max_years=3,
        status="active",
        raw_payload={},
    )
    db_session.add(job)
    db_session.commit()

    report = get_candidate_job_matches(db_session, candidate.id)
    assert report is not None
    assert [match.job.id for match in report.matches] == [job.id]
    assert not report.excluded_jobs
    assert "0–3 years listed" in report.matches[0].reasons[0]


def test_minimum_above_fresher_cap_is_reported_as_exclusion(db_session):
    from careerdemon.services.matching import get_candidate_job_matches
    from careerdemon.database.models import CandidateProfile, Company, JobPosting, JobSource
    from careerdemon.services.jobs import normalize_company_name

    candidate = CandidateProfile(
        full_name="Excluded Candidate",
        target_roles=["Applied AI Engineer"],
        preferred_countries=["India"],
        preferred_work_modes=["remote"],
    )
    company = Company(
        name="Senior Range Labs",
        normalized_name=normalize_company_name("Senior Range Labs"),
    )
    source = JobSource(
        name="Senior Range Manual",
        source_type="manual",
        base_url="https://senior-range.example/jobs",
    )
    db_session.add_all([candidate, company, source])
    db_session.flush()
    job = JobPosting(
        company_id=company.id,
        source_id=source.id,
        external_id="senior-range-1",
        title="Applied AI Engineer",
        canonical_url="https://senior-range.example/jobs/1",
        country="India",
        work_mode="remote",
        experience_min_years=3,
        experience_max_years=5,
        status="active",
        raw_payload={},
    )
    db_session.add(job)
    db_session.commit()

    report = get_candidate_job_matches(db_session, candidate.id)
    assert report is not None
    assert not report.matches
    assert len(report.excluded_jobs) == 1
    assert report.excluded_jobs[0].reasons[0].startswith("Minimum experience exceeds 2 years")


def test_default_match_response_covers_dashboard_job_limit(db_session):
    """The default match result must cover the dashboard's 100-job feed."""
    from careerdemon.database.models import CandidateProfile, Company, JobPosting, JobSource
    from careerdemon.services.jobs import normalize_company_name

    candidate = CandidateProfile(
        full_name="Broad Match Candidate",
        target_roles=["Python Backend Engineer"],
        preferred_countries=["India"],
        preferred_work_modes=["remote"],
    )
    company = Company(
        name="Many Jobs Labs",
        normalized_name=normalize_company_name("Many Jobs Labs"),
    )
    source = JobSource(
        name="Many Jobs Manual",
        source_type="manual",
        base_url="https://many-jobs.example/jobs",
    )
    db_session.add_all([candidate, company, source])
    db_session.flush()
    postings = [
        JobPosting(
            company_id=company.id,
            source_id=source.id,
            external_id=f"many-{index}",
            title="Python Backend Engineer",
            canonical_url=f"https://many-jobs.example/jobs/{index}",
            country="India",
            work_mode="remote",
            status="active",
            raw_payload={},
        )
        for index in range(25)
    ]
    db_session.add_all(postings)
    db_session.commit()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.get(f"/api/v1/candidates/{candidate.id}/matches")
        assert response.status_code == 200
        assert len(response.json()["matches"]) == 25
        assert response.json()["excluded_jobs"] == []
    finally:
        app.dependency_overrides.pop(get_db, None)
