import pytest
from django.contrib.auth import get_user_model

REGISTER = "/api/v1/auth/register/"
LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/token/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"


def register_payload(**overrides):
    data = {
        "username": "newuser",
        "email": "new@example.com",
        "password": "StrongPass123!",
        "password_confirm": "StrongPass123!",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
def test_register_returns_user_and_tokens(api_client):
    response = api_client.post(REGISTER, register_payload(), format="json")

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["username"] == "newuser"
    assert body["user"]["email"] == "new@example.com"
    assert "password" not in body["user"]
    assert body["access"]
    assert body["refresh"]
    assert body["expires_in"] == 1800

    user = get_user_model().objects.get(username="newuser")
    assert user.password != "StrongPass123!"
    assert user.check_password("StrongPass123!")
    assert user.is_staff is False


@pytest.mark.django_db
def test_register_duplicate_username_is_validation_error(api_client):
    api_client.post(REGISTER, register_payload(), format="json")
    response = api_client.post(
        REGISTER,
        register_payload(email="other@example.com"),
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "username" in response.json()["error"]["details"]


@pytest.mark.django_db
def test_register_password_mismatch_is_rejected(api_client):
    response = api_client.post(
        REGISTER,
        register_payload(password_confirm="DifferentPass123!"),
        format="json",
    )

    assert response.status_code == 400
    assert "password_confirm" in response.json()["error"]["details"]


@pytest.mark.django_db
def test_register_weak_password_is_rejected(api_client):
    response = api_client.post(
        REGISTER,
        register_payload(password="123", password_confirm="123"),
        format="json",
    )

    assert response.status_code == 400
    assert "password" in response.json()["error"]["details"]


@pytest.mark.django_db
def test_register_ignores_privilege_fields(api_client):
    response = api_client.post(
        REGISTER,
        register_payload(is_staff=True, is_superuser=True),
        format="json",
    )

    assert response.status_code == 201
    user = get_user_model().objects.get(username="newuser")
    assert user.is_staff is False
    assert user.is_superuser is False


@pytest.mark.django_db
def test_login_returns_tokens_and_user(api_client, user):
    response = api_client.post(
        LOGIN,
        {"username": "alice", "password": "StrongPass123!"},
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["username"] == "alice"
    assert body["access"]
    assert body["refresh"]


@pytest.mark.django_db
def test_login_wrong_password_is_generic(api_client, user):
    response = api_client.post(
        LOGIN,
        {"username": "alice", "password": "wrong-password"},
        format="json",
    )

    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    assert "password" not in body["error"]["message"].lower()


@pytest.mark.django_db
def test_login_unknown_user_uses_same_error(api_client):
    response = api_client.post(
        LOGIN,
        {"username": "nobody", "password": "whatever123"},
        format="json",
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"


@pytest.mark.django_db
def test_refresh_rotates_and_blacklists_old_refresh(api_client, user):
    login = api_client.post(
        LOGIN,
        {"username": "alice", "password": "StrongPass123!"},
        format="json",
    ).json()
    old_refresh = login["refresh"]

    refresh_response = api_client.post(
        REFRESH,
        {"refresh": old_refresh},
        format="json",
    )

    assert refresh_response.status_code == 200
    assert refresh_response.json()["access"]
    assert refresh_response.json()["refresh"]
    assert refresh_response.json()["refresh"] != old_refresh

    reused = api_client.post(REFRESH, {"refresh": old_refresh}, format="json")
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


@pytest.mark.django_db
def test_logout_blacklists_refresh(api_client, user):
    login = api_client.post(
        LOGIN,
        {"username": "alice", "password": "StrongPass123!"},
        format="json",
    ).json()

    logout = api_client.post(LOGOUT, {"refresh": login["refresh"]}, format="json")
    assert logout.status_code == 204

    reused = api_client.post(REFRESH, {"refresh": login["refresh"]}, format="json")
    assert reused.status_code == 401


@pytest.mark.django_db
def test_logout_invalid_refresh_is_idempotent(api_client):
    response = api_client.post(LOGOUT, {"refresh": "not-a-token"}, format="json")
    assert response.status_code == 204


@pytest.mark.django_db
def test_me_requires_auth_and_returns_only_current_user(api_client, user, other_user):
    unauth = api_client.get(ME)
    assert unauth.status_code == 401

    api_client.force_authenticate(user=user)
    response = api_client.get(ME)
    assert response.status_code == 200
    assert response.json()["username"] == "alice"

    api_client.force_authenticate(user=other_user)
    response = api_client.get(ME)
    assert response.json()["username"] == "bob"


@pytest.mark.django_db
def test_login_is_rate_limited(api_client, user):
    for _ in range(5):
        api_client.post(
            LOGIN,
            {"username": "alice", "password": "wrong-password"},
            format="json",
        )
    response = api_client.post(
        LOGIN,
        {"username": "alice", "password": "wrong-password"},
        format="json",
    )
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"


@pytest.mark.django_db
def test_soft_deleted_user_cannot_use_access_or_refresh(api_client, user):
    from apps.users.services import soft_delete_user

    login = api_client.post(
        LOGIN,
        {"username": "alice", "password": "StrongPass123!"},
        format="json",
    ).json()
    soft_delete_user(user)

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login['access']}")
    assert api_client.get(ME).status_code == 401

    refreshed = api_client.post(REFRESH, {"refresh": login["refresh"]}, format="json")
    assert refreshed.status_code == 401

    logged_in_again = api_client.post(
        LOGIN,
        {"username": "alice", "password": "StrongPass123!"},
        format="json",
    )
    assert logged_in_again.status_code == 401


@pytest.mark.django_db
def test_inactive_user_cannot_use_access_or_refresh(api_client, user):
    login = api_client.post(
        LOGIN,
        {"username": "alice", "password": "StrongPass123!"},
        format="json",
    ).json()
    user.is_active = False
    user.save(update_fields=["is_active"])

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login['access']}")
    assert api_client.get(ME).status_code == 401
    assert api_client.post(REFRESH, {"refresh": login["refresh"]}, format="json").status_code == 401
