from fastapi.testclient import TestClient

from careerdemon.config import Settings
from careerdemon.main import app


def test_api_rejects_untrusted_browser_origin_on_write_requests():
    response = TestClient(app).post(
        "/api/v1/candidates",
        json={},
        headers={"Origin": "https://untrusted.example"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Untrusted browser origin."


def test_api_allows_configured_local_browser_origin():
    response = TestClient(app).get(
        "/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_server_binding_rejects_non_loopback_addresses():
    try:
        Settings(_env_file=None, app_host="0.0.0.0")
    except ValueError:
        return
    raise AssertionError("Non-loopback binding should be rejected")


def test_server_binding_accepts_loopback_addresses():
    assert Settings(_env_file=None, app_host="127.0.0.1").app_host == "127.0.0.1"
    assert Settings(_env_file=None, app_host="localhost").app_host == "localhost"
