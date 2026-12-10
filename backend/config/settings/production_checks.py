"""Fail-fast validation for production deployments."""

from __future__ import annotations

from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured

_INSECURE_SECRET_MARKERS = (
    "dev-insecure",
    "replace-with",
    "change-me",
    "changeme",
    "your-secret",
    "example",
    "django-insecure",
    "todo",
)

_DEFAULT_DATABASE_URL = "postgres://mindflow:mindflow@127.0.0.1:5432/mindflow"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ImproperlyConfigured(message)


def validate_production_config(
    *,
    secret_key: str,
    database_url: str,
    cache_url: str,
    allowed_hosts: list[str],
    debug: bool,
) -> None:
    _require(not debug, "DJANGO_DEBUG must be false in production.")

    _require(bool(secret_key), "DJANGO_SECRET_KEY is required in production.")
    _require(
        len(secret_key) >= 50,
        "DJANGO_SECRET_KEY must be at least 50 characters in production.",
    )
    lowered_secret = secret_key.lower()
    _require(
        not any(marker in lowered_secret for marker in _INSECURE_SECRET_MARKERS),
        "DJANGO_SECRET_KEY contains a development/example placeholder.",
    )

    _require(
        bool(database_url),
        "DATABASE_URL must be explicitly configured in production.",
    )
    _require(
        database_url != _DEFAULT_DATABASE_URL,
        "DATABASE_URL must not use the local development default in production.",
    )
    parsed = urlparse(database_url)
    _require(
        parsed.scheme in {"postgres", "postgresql"},
        "DATABASE_URL must point to PostgreSQL in production.",
    )
    _require(
        bool(parsed.hostname) and bool((parsed.path or "").lstrip("/")),
        "DATABASE_URL must include a host and database name.",
    )

    _require(
        bool(cache_url),
        "CACHE_URL must be configured to a shared Redis cache in production.",
    )
    _require(
        cache_url.startswith(("redis://", "rediss://")),
        "CACHE_URL must use redis:// or rediss:// in production.",
    )

    _require(
        bool(allowed_hosts),
        "DJANGO_ALLOWED_HOSTS must be configured in production.",
    )
    _require(
        "*" not in allowed_hosts,
        "DJANGO_ALLOWED_HOSTS must not contain '*' in production.",
    )
