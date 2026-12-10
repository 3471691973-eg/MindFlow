import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_returns_ok_version_and_request_id():
    response = APIClient().get("/api/v1/health/")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "mindflow-api"
    assert body["version"] == "0.1.0"
    assert body["database"] == "ok"
    assert body["environment"] == "test"
    assert response["X-Request-Id"].startswith("req_")


@pytest.mark.django_db
def test_health_echoes_valid_client_request_id():
    response = APIClient().get("/api/v1/health/", HTTP_X_REQUEST_ID="req_android_smoke_001")

    assert response.status_code == 200
    assert response["X-Request-Id"] == "req_android_smoke_001"


def test_openapi_schema_is_available():
    response = APIClient().get("/api/schema/")

    assert response.status_code == 200
    assert b"MindFlow API" in response.content


@pytest.mark.django_db
def test_method_not_allowed_uses_uniform_error_envelope():
    response = APIClient().post("/api/v1/health/")

    assert response.status_code == 405
    body = response.json()
    assert body["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert body["error"]["request_id"]
    assert response["X-Request-Id"]
