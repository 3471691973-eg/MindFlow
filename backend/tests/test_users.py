import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_create_user_normalizes_email_and_hashes_password():
    user_model = get_user_model()

    user = user_model.objects.create_user(email="Alice@Example.COM", password="secret123")

    assert user.email == "alice@example.com"
    assert user.check_password("secret123")
    assert user.is_active is True
    assert user.is_staff is False


@pytest.mark.django_db
def test_create_superuser_sets_flags():
    user_model = get_user_model()

    user = user_model.objects.create_superuser(email="admin@example.com", password="secret123")

    assert user.is_staff is True
    assert user.is_superuser is True
