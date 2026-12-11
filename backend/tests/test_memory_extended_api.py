import pytest

ENTRIES = "/api/v1/memory/entries/"
PROFILE = "/api/v1/memory/profile/"
SETTINGS = "/api/v1/memory/settings/"
AUDIT = "/api/v1/memory/audit/"
SEARCH = "/api/v1/memory/search/"
DREAMING = "/api/v1/memory/dreaming/"
VECTOR_STATUS = "/api/v1/memory/vector/status/"


@pytest.mark.django_db
def test_dreaming_trigger_and_user_isolation(auth_client, other_auth_client):
    created = auth_client.post(DREAMING)
    assert created.status_code == 202
    body = created.json()
    assert body["status"] == "pending"
    run_id = body["id"]

    duplicate = auth_client.post(DREAMING)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "MEMORY_DREAMING_RUNNING"

    listing = auth_client.get(DREAMING)
    assert listing.status_code == 200
    assert len(listing.json()) == 1

    detail = auth_client.get(f"{DREAMING}{run_id}/")
    assert detail.status_code == 200
    assert other_auth_client.get(f"{DREAMING}{run_id}/").status_code == 404


@pytest.mark.django_db
def test_dreaming_rejected_when_memory_off(auth_client):
    auth_client.patch(SETTINGS, {"mode": "off"}, format="json")
    response = auth_client.post(DREAMING)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "MEMORY_DISABLED"


@pytest.mark.django_db
def test_audit_list_does_not_expose_memory_body(auth_client):
    auth_client.post(
        ENTRIES,
        {"text": "用户正在开发 MindFlow 项目", "category": "project"},
        format="json",
    )
    response = auth_client.get(AUDIT)
    assert response.status_code == 200
    results = response.json()["results"]
    assert any(item["action"] == "entry_created" for item in results)
    assert all("text" not in item["details"] for item in results)


@pytest.mark.django_db
def test_search_endpoint(auth_client):
    auth_client.post(
        ENTRIES,
        {"text": "用户正在开发 MindFlow 项目", "category": "project"},
        format="json",
    )
    response = auth_client.get(f"{SEARCH}?q=MindFlow")
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "MindFlow"
    assert any("MindFlow" in item["entry"]["text"] for item in body["results"])

    assert auth_client.get(SEARCH).status_code == 400


@pytest.mark.django_db
def test_logical_delete_hides_entry_everywhere(auth_client):
    created = auth_client.post(
        ENTRIES,
        {"text": "用户喜欢喝咖啡", "category": "preference"},
        format="json",
    ).json()
    entry_id = created["id"]

    deleted = auth_client.delete(f"{ENTRIES}{entry_id}/")
    assert deleted.status_code == 204
    assert auth_client.get(f"{ENTRIES}{entry_id}/").status_code == 404
    assert auth_client.get(ENTRIES).json()["count"] == 0
    assert "咖啡" not in auth_client.get(PROFILE).json()["content"]


@pytest.mark.django_db
def test_settings_extended_fields_and_validation(auth_client):
    response = auth_client.patch(
        SETTINGS,
        {
            "auto_write_threshold": 0.9,
            "pending_threshold": 0.5,
            "auto_write_enabled": False,
            "retrieval_top_k": 5,
        },
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["auto_write_threshold"] == 0.9
    assert body["pending_threshold"] == 0.5
    assert body["auto_write_enabled"] is False
    assert body["retrieval_top_k"] == 5

    invalid = auth_client.patch(
        SETTINGS,
        {"auto_write_threshold": 0.6, "pending_threshold": 0.8},
        format="json",
    )
    assert invalid.status_code == 400


@pytest.mark.django_db
def test_vector_status_is_user_scoped(auth_client, other_auth_client):
    response = auth_client.get(VECTOR_STATUS)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"enabled", "available", "counts"}
    other = other_auth_client.get(VECTOR_STATUS).json()
    assert all(value == 0 for value in other["counts"].values())
