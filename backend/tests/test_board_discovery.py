"""API tests for evidence-backed public ATS board discovery."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from careerdemon.database.models import BoardDiscoveryCandidate, DiscoverySource
from careerdemon.database.session import get_db
from careerdemon.main import app
from careerdemon.services.board_discovery import BoardReference, BoardVerification


def _client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_discover_persists_page_evidence_and_provider_verification(db_session, monkeypatch):
    from careerdemon.api import board_discovery

    monkeypatch.setattr(
        board_discovery,
        "discover_board_references",
        lambda url: [
            BoardReference(
                provider="greenhouse",
                board_id="acme",
                board_url="https://boards.greenhouse.io/acme",
                evidence_excerpt="boards.greenhouse.io/acme",
            )
        ],
    )
    monkeypatch.setattr(
        board_discovery,
        "verify_board_reference",
        lambda provider, board_id: BoardVerification(True, 200, 4, "Provider API confirmed."),
    )
    client = _client(db_session)
    try:
        response = client.post(
            "/api/v1/board-discovery",
            json={
                "company_name": "Acme",
                "careers_url": "https://acme.example/careers",
                "company_website_url": "https://acme.example",
                "country": "India",
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["provider"] == "greenhouse"
        assert body[0]["board_id"] == "acme"
        assert body[0]["evidence_excerpt"] == "boards.greenhouse.io/acme"
        assert body[0]["verified"] is True
        assert body[0]["discovered_job_count"] == 4
        assert body[0]["status"] == "pending"
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_unverified_board_cannot_be_promoted(db_session, monkeypatch):
    from careerdemon.api import board_discovery

    monkeypatch.setattr(
        board_discovery,
        "discover_board_references",
        lambda url: [
            BoardReference(
                "lever", "acme", "https://jobs.lever.co/acme", "jobs.lever.co/acme"
            )
        ],
    )
    monkeypatch.setattr(
        board_discovery,
        "verify_board_reference",
        lambda provider, board_id: BoardVerification(False, 404, None, "Not found."),
    )
    client = _client(db_session)
    try:
        created = client.post(
            "/api/v1/board-discovery",
            json={"company_name": "Acme", "careers_url": "https://acme.example/careers"},
        )
        assert created.status_code == 200
        candidate_id = created.json()[0]["id"]
        promoted = client.post(f"/api/v1/board-discovery/{candidate_id}/add")
        assert promoted.status_code == 409
        assert db_session.query(DiscoverySource).count() == 0
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_verified_candidate_requires_explicit_add_and_can_be_dismissed(db_session, monkeypatch):
    from careerdemon.api import board_discovery

    monkeypatch.setattr(
        board_discovery,
        "discover_board_references",
        lambda url: [
            BoardReference(
                "ashby", "acme", "https://jobs.ashbyhq.com/acme", "jobs.ashbyhq.com/acme"
            )
        ],
    )
    monkeypatch.setattr(
        board_discovery,
        "verify_board_reference",
        lambda provider, board_id: BoardVerification(True, 200, 2, "Verified."),
    )
    client = _client(db_session)
    try:
        created = client.post(
            "/api/v1/board-discovery",
            json={"company_name": "Acme", "careers_url": "https://acme.example/careers"},
        )
        candidate_id = created.json()[0]["id"]
        assert db_session.query(DiscoverySource).count() == 0
        dismissed = client.post(f"/api/v1/board-discovery/{candidate_id}/dismiss")
        assert dismissed.status_code == 200
        assert dismissed.json()["status"] == "dismissed"
        assert db_session.query(DiscoverySource).count() == 0
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_discovered_board_can_be_promoted_to_registry(db_session, monkeypatch):
    from careerdemon.api import board_discovery

    monkeypatch.setattr(
        board_discovery,
        "discover_board_references",
        lambda url: [
            BoardReference(
                "greenhouse", "acme", "https://boards.greenhouse.io/acme", "boards.greenhouse.io/acme"
            )
        ],
    )
    monkeypatch.setattr(
        board_discovery,
        "verify_board_reference",
        lambda provider, board_id: BoardVerification(True, 200, 3, "Verified."),
    )
    client = _client(db_session)
    try:
        created = client.post(
            "/api/v1/board-discovery",
            json={"company_name": "Acme", "careers_url": "https://acme.example/careers"},
        )
        candidate_id = created.json()[0]["id"]
        added = client.post(f"/api/v1/board-discovery/{candidate_id}/add")
        assert added.status_code == 200
        assert added.json()["status"] == "added"
        source = db_session.query(DiscoverySource).one()
        assert (source.provider, source.board_id, source.company_name) == (
            "greenhouse", "acme", "Acme"
        )
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)
