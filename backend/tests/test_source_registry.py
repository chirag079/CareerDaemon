"""Tests for the persisted ATS source registry and independent sync behavior."""
from fastapi.testclient import TestClient

from careerdemon.database.models import DiscoverySource
from careerdemon.database.session import get_db
from careerdemon.main import app


def _client(db_session):
    def override_get_db():
        yield db_session
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_source_registry_crud_supports_expanded_ats_provider(db_session):
    client = _client(db_session)
    try:
        created = client.post("/api/v1/discovery-sources", json={
            "provider": "workable", "company_name": "Acme", "board_id": "acme",
            "country": "India", "careers_url": "https://acme.example/careers"
        })
        assert created.status_code == 201
        source_id = created.json()["id"]
        assert created.json()["provider"] == "workable"
        assert client.get("/api/v1/discovery-sources").json()[0]["board_id"] == "acme"

        disabled = client.patch(f"/api/v1/discovery-sources/{source_id}", json={"enabled": False})
        assert disabled.status_code == 200
        assert disabled.json()["enabled"] is False

        enabled = client.patch(f"/api/v1/discovery-sources/{source_id}", json={"enabled": True})
        assert enabled.status_code == 200
        assert enabled.json()["enabled"] is True

        removed = client.delete(f"/api/v1/discovery-sources/{source_id}")
        assert removed.status_code == 204
        assert client.get("/api/v1/discovery-sources").json() == []
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_source_registry_rejects_duplicate_provider_board(db_session):
    client = _client(db_session)
    payload = {"provider": "teamtailor", "company_name": "Acme", "board_id": "acme"}
    try:
        assert client.post("/api/v1/discovery-sources", json=payload).status_code == 201
        duplicate = client.post("/api/v1/discovery-sources", json=payload)
        assert duplicate.status_code == 409
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)


def test_source_registry_sync_isolates_provider_failures(db_session, monkeypatch):
    from careerdemon.api.recruiter_intelligence import FETCHERS

    def good(**kwargs):
        return []

    def broken(**kwargs):
        raise RuntimeError("upstream outage")

    good_source = DiscoverySource(
        provider="breezy", company_name="Good Co", board_id="good", enabled=True
    )
    bad_source = DiscoverySource(
        provider="workable", company_name="Broken Co", board_id="broken", enabled=True
    )
    db_session.add_all([good_source, bad_source])
    db_session.commit()
    monkeypatch.setitem(FETCHERS, "breezy", (good, "board_id"))
    monkeypatch.setitem(FETCHERS, "workable", (broken, "board_id"))

    client = _client(db_session)
    try:
        response = client.post("/api/v1/discovery-sources/sync", json={})
        assert response.status_code == 200
        data = response.json()
        assert data["failed_sources"] == 1
        assert len(data["sources"]) == 2
        by_provider = {item["provider"]: item for item in data["sources"]}
        assert by_provider["breezy"]["fetched"] == 0
        assert by_provider["workable"]["error"].startswith("RuntimeError:")
    finally:
        client.close()
        app.dependency_overrides.pop(get_db, None)
