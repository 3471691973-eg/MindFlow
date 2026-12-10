"""Test settings.

Tests run against PostgreSQL, matching production constraints (JSONB, partial
unique indexes, CHECK constraints). Do not switch this to SQLite.
"""

from .dev import *  # noqa: F401,F403

ENVIRONMENT = "test"
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

DATABASES["default"]["TEST"] = {"NAME": "test_mindflow"}  # noqa: F405
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
