from fastapi.testclient import TestClient

from careerdemon.main import app


client = TestClient(app)


def test_health_endpoint_does_not_expose_configuration_secrets():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "api_key" not in response.text.lower()


def test_model_status_reports_configuration_without_credentials():
    response = client.get("/api/v1/system/models")
    assert response.status_code == 200
    payload = response.json()
    assert payload["ollama"]["configured"] is True
    assert "api_key" not in response.text.lower()
