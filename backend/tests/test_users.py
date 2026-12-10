import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_create_user_normalizes_username_email_and_hashes_password():
    user_model = get_user_model()

    user = user_model.objects.create_user(
        username="Alice",
        email="Alice@Example.COM",
        password="secret123",
    )

    assert user.username == "alice"
    assert user.email == "alice@example.com"
    assert user.check_password("secret123")
    assert user.is_active is True
    assert user.is_staff is False


@pytest.mark.django_db
def test_create_superuser_sets_flags():
    user_model = get_user_model()

    user = user_model.objects.create_superuser(
        username="admin",
        email="admin@example.com",
        password="secret123",
    )

    assert user.is_staff is True
    assert user.is_superuser is True


@pytest.mark.django_db
def test_user_without_email_is_allowed():
    user_model = get_user_model()

    user = user_model.objects.create_user(username="noemail", password="secret123")

    assert user.email is None
