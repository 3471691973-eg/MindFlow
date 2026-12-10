"""Production settings.

Required environment variables are validated at startup; secrets must come
from the environment (or a secret manager), never from the repository.
"""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403
from .production_checks import validate_production_config

DEBUG = False
ENVIRONMENT = "production"

_RAW_DATABASE_URL = env("DATABASE_URL", default="")  # noqa: F405
validate_production_config(
    secret_key=SECRET_KEY,
    database_url=_RAW_DATABASE_URL,
    cache_url=CACHE_URL,
    allowed_hosts=env.list("DJANGO_ALLOWED_HOSTS", default=[]),  # noqa: F405
    debug=DEBUG,
)

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])  # noqa: F405

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)  # noqa: F405
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)  # noqa: F405
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
