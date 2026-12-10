"""Shared Django settings for MindFlow."""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    DJANGO_CSRF_TRUSTED_ORIGINS=(list, []),
    DB_CONN_MAX_AGE=(int, 60),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-insecure-mindflow-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

ENVIRONMENT = env("DJANGO_ENV", default="development")
APP_VERSION = env("APP_VERSION", default="0.1.0")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "apps.common",
    "apps.users",
    "apps.external_messages",
    "apps.tasks",
    "apps.memory",
    "apps.ai",
    "apps.integrations",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.RequestIdMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgres://mindflow:mindflow@127.0.0.1:5432/mindflow",
    )
}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)

AUTH_USER_MODEL = "users.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Cache / Redis
# Redis is optional at this stage. Set CACHE_URL to enable the Redis backend.
# Celery is intentionally not enabled in the skeleton.
# ---------------------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="")
CACHE_URL = env("CACHE_URL", default="")

if CACHE_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": CACHE_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "mindflow-local",
        }
    }

# ---------------------------------------------------------------------------
# DRF
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "apps.users.authentication.ActiveUserJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.common.exception_handler.api_exception_handler",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "DEFAULT_THROTTLE_RATES": {
        "auth_login": "5/min",
        "auth_register": "3/hour",
        "auth_refresh": "10/min",
        "chat": "30/min",
        "memory_write": "30/min",
    },
}

# ---------------------------------------------------------------------------
# AI / DeepSeek
# Keys are server-side only. Missing config must produce a clear error, never
# a fake successful response.
# ---------------------------------------------------------------------------
AI_PROVIDER = env("AI_PROVIDER", default="deepseek")
DEEPSEEK_API_KEY = env("DEEPSEEK_API_KEY", default="")
DEEPSEEK_BASE_URL = env("DEEPSEEK_BASE_URL", default="https://api.deepseek.com")
DEEPSEEK_MODEL = env(
    "DEEPSEEK_MODEL",
    default=env("DEEPSEEK_CHAT_MODEL", default="deepseek-chat"),
)
AI_TIMEOUT = env.int(
    "AI_TIMEOUT",
    default=env.int("DEEPSEEK_TIMEOUT_SECONDS", default=60),
)
AI_MAX_TOKENS = env.int("AI_MAX_TOKENS", default=1024)
AI_TEMPERATURE = env.float("AI_TEMPERATURE", default=0.7)
AI_MAX_CONTEXT_MESSAGES = env.int("AI_MAX_CONTEXT_MESSAGES", default=20)
AI_MAX_CONTEXT_TOKENS = env.int("AI_MAX_CONTEXT_TOKENS", default=16000)
AI_MEMORY_EXTRACTION_ENABLED = env.bool("AI_MEMORY_EXTRACTION_ENABLED", default=True)

# Durable memory-extraction worker (management command; no Celery required).
MEMORY_EXTRACTION_MAX_ATTEMPTS = env.int("MEMORY_EXTRACTION_MAX_ATTEMPTS", default=3)
MEMORY_EXTRACTION_STALE_MINUTES = env.int("MEMORY_EXTRACTION_STALE_MINUTES", default=10)
MEMORY_EXTRACTION_BATCH_SIZE = env.int("MEMORY_EXTRACTION_BATCH_SIZE", default=20)

# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------
MEMORY_MAX_ACTIVE_ENTRIES = env.int("MEMORY_MAX_ACTIVE_ENTRIES", default=200)
MEMORY_MAX_TEXT_CHARS = env.int("MEMORY_MAX_TEXT_CHARS", default=120)
MEMORY_MAX_PROFILE_CHARS = env.int("MEMORY_MAX_PROFILE_CHARS", default=1200)
MEMORY_RETRIEVAL_TOP_K = env.int("MEMORY_RETRIEVAL_TOP_K", default=8)
MEMORY_SNAPSHOT_KEEP = env.int("MEMORY_SNAPSHOT_KEEP", default=20)
MEMORY_NEAR_DUPLICATE_THRESHOLD = env.float("MEMORY_NEAR_DUPLICATE_THRESHOLD", default=0.65)

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=30)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=30)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "MindFlow API",
    "DESCRIPTION": "MindFlow 个人 AI 助手后端 API",
    "VERSION": APP_VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# ---------------------------------------------------------------------------
# Logging: request_id is injected by RequestIdMiddleware via a contextvar.
# Never log message bodies, tokens, passwords or platform secrets.
# ---------------------------------------------------------------------------
LOG_LEVEL = env("LOG_LEVEL", default="INFO")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {
            "()": "apps.common.request_context.RequestIdFilter",
        },
    },
    "formatters": {
        "standard": {
            "format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "standard",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": LOG_LEVEL,
    },
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "django.security": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}
