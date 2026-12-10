import pytest
from django.core.exceptions import ImproperlyConfigured

from config.settings.production_checks import validate_production_config

VALID = {
    "secret_key": "s" * 60,
    "database_url": "postgres://mindflow:strong@db.example.com:5432/mindflow",
    "cache_url": "redis://cache.example.com:6379/1",
    "allowed_hosts": ["api.example.com"],
    "debug": False,
}


@pytest.mark.parametrize(
    "overrides",
    [
        {"debug": True},
        {"secret_key": ""},
        {"secret_key": "short"},
        {"secret_key": "replace-with-a-real-secret"},
        {"secret_key": "dev-insecure-key"},
        {"database_url": ""},
        {"database_url": "postgres://mindflow:mindflow@127.0.0.1:5432/mindflow"},
        {"database_url": "sqlite:///tmp/db.sqlite3"},
        {"cache_url": ""},
        {"cache_url": "locmem://"},
        {"allowed_hosts": []},
        {"allowed_hosts": ["*"]},
    ],
)
def test_insecure_production_config_fails(overrides):
    values = {**VALID, **overrides}
    with pytest.raises(ImproperlyConfigured):
        validate_production_config(**values)


def test_valid_production_config_passes():
    validate_production_config(**VALID)
