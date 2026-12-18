"""Shared Django settings for MindFlow."""

from datetime import timedelta
from pathlib import Path
import sys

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
    "apps.projects",
    "apps.external_messages",
    "apps.tasks",
    "apps.memory",
    "apps.agent",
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
AI_INPUT_PRICE_PER_1M_USD = env.float("AI_INPUT_PRICE_PER_1M_USD", default=0.0)
AI_OUTPUT_PRICE_PER_1M_USD = env.float("AI_OUTPUT_PRICE_PER_1M_USD", default=0.0)
AI_MEMORY_EXTRACTION_ENABLED = env.bool("AI_MEMORY_EXTRACTION_ENABLED", default=True)

# ---------------------------------------------------------------------------
# M7: multi-message context understanding & intelligent task discovery
# ---------------------------------------------------------------------------
M7_ANALYSIS_ENABLED = env.bool("M7_ANALYSIS_ENABLED", default=True)
M7_ANALYSIS_MAX_ATTEMPTS = env.int("M7_ANALYSIS_MAX_ATTEMPTS", default=3)
M7_ANALYSIS_BATCH_MESSAGES = env.int("M7_ANALYSIS_BATCH_MESSAGES", default=30)
M7_ANALYSIS_CONTEXT_MESSAGES = env.int("M7_ANALYSIS_CONTEXT_MESSAGES", default=20)
M7_ANALYSIS_MAX_CONTEXT_CHARS = env.int("M7_ANALYSIS_MAX_CONTEXT_CHARS", default=12000)
M7_ANALYSIS_MAX_MESSAGE_CHARS = env.int("M7_ANALYSIS_MAX_MESSAGE_CHARS", default=2000)
M7_ANALYSIS_STALE_MINUTES = env.int("M7_ANALYSIS_STALE_MINUTES", default=15)
M7_ANALYSIS_RETRY_BASE_SECONDS = env.int("M7_ANALYSIS_RETRY_BASE_SECONDS", default=60)
M7_ANALYSIS_MAX_RETRY_SECONDS = env.int("M7_ANALYSIS_MAX_RETRY_SECONDS", default=3600)
M7_ANALYSIS_DEBOUNCE_SECONDS = env.int("M7_ANALYSIS_DEBOUNCE_SECONDS", default=0)
M7_ANALYSIS_MAX_ITEMS = env.int("M7_ANALYSIS_MAX_ITEMS", default=20)
M7_ANALYSIS_MAX_TOKENS = env.int("M7_ANALYSIS_MAX_TOKENS", default=2000)
M7_ANALYSIS_JSON_MODE = env.bool("M7_ANALYSIS_JSON_MODE", default=True)
M7_ANALYSIS_SCHEMA_VERSION = env("M7_ANALYSIS_SCHEMA_VERSION", default="1.0")
M7_RETRIEVAL_LIMIT = env.int("M7_RETRIEVAL_LIMIT", default=8)
M7_RETRIEVAL_MESSAGE_LIMIT = env.int("M7_RETRIEVAL_MESSAGE_LIMIT", default=6)
M7_RETRIEVAL_SYNONYMS_ENABLED = env.bool("M7_RETRIEVAL_SYNONYMS_ENABLED", default=True)
M7_RETRIEVAL_PROJECT_ALIAS_ENABLED = env.bool("M7_RETRIEVAL_PROJECT_ALIAS_ENABLED", default=True)
M7_CONFIDENCE_HIGH = env.float("M7_CONFIDENCE_HIGH", default=0.80)
M7_CONFIDENCE_MEDIUM = env.float("M7_CONFIDENCE_MEDIUM", default=0.55)
M7_PROJECT_MATCH_HIGH = env.float("M7_PROJECT_MATCH_HIGH", default=0.75)
M7_PROJECT_MATCH_MEDIUM = env.float("M7_PROJECT_MATCH_MEDIUM", default=0.45)
M7_MEMORY_LINK_ENABLED = env.bool("M7_MEMORY_LINK_ENABLED", default=True)

# Durable memory-extraction worker (management command; no Celery required).

# ---------------------------------------------------------------------------
# M8: high-autonomy personal agent
# ---------------------------------------------------------------------------
AGENT_ENABLED = env.bool("AGENT_ENABLED", default=True)
AGENT_WORKSPACE_ROOT = env(
    "AGENT_WORKSPACE_ROOT", default=str(BASE_DIR / "agent_workspaces")
)
AGENT_MAX_CONTEXT_CHARS = env.int("AGENT_MAX_CONTEXT_CHARS", default=12000)
AGENT_PLAN_MAX_STEPS = env.int("AGENT_PLAN_MAX_STEPS", default=12)
AGENT_PLAN_MAX_REPAIR_ATTEMPTS = env.int("AGENT_PLAN_MAX_REPAIR_ATTEMPTS", default=1)
AGENT_APPROVAL_TTL_SECONDS = env.int("AGENT_APPROVAL_TTL_SECONDS", default=3600)
AGENT_MAX_TOOL_OUTPUT_BYTES = env.int("AGENT_MAX_TOOL_OUTPUT_BYTES", default=65536)
AGENT_MAX_FILE_BYTES = env.int("AGENT_MAX_FILE_BYTES", default=200000)
AGENT_COMMAND_TIMEOUT_SECONDS = env.int("AGENT_COMMAND_TIMEOUT_SECONDS", default=60)
AGENT_JOB_LEASE_SECONDS = env.int("AGENT_JOB_LEASE_SECONDS", default=120)
AGENT_TOOL_CPU_SECONDS = env.int("AGENT_TOOL_CPU_SECONDS", default=60)
AGENT_TOOL_MEMORY_MB = env.int("AGENT_TOOL_MEMORY_MB", default=512)
AGENT_TOOL_FSIZE_MB = env.int("AGENT_TOOL_FSIZE_MB", default=16)
AGENT_TEST_COMMANDS = {
    "workspace_unittest": {
        "label": "工作区 unittest（白名单固定命令）",
        "argv": [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        "timeout_seconds": 60,
    }
}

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
MEMORY_CANDIDATE_MAX_PER_TURN = env.int("MEMORY_CANDIDATE_MAX_PER_TURN", default=5)
MEMORY_CONTEXT_MAX_CHARS = env.int("MEMORY_CONTEXT_MAX_CHARS", default=2000)

# Automatic memory (extraction -> confidence -> relation -> write / pending / drop).
MEMORY_AUTO_WRITE_ENABLED = env.bool("MEMORY_AUTO_WRITE_ENABLED", default=True)
MEMORY_AUTO_WRITE_THRESHOLD = env.float("MEMORY_AUTO_WRITE_THRESHOLD", default=0.85)
MEMORY_PENDING_THRESHOLD = env.float("MEMORY_PENDING_THRESHOLD", default=0.60)
MEMORY_RELATION_NEAR_DUPLICATE = env.float("MEMORY_RELATION_NEAR_DUPLICATE", default=0.40)
MEMORY_RELATION_SUPERSEDE = env.float("MEMORY_RELATION_SUPERSEDE", default=0.55)
MEMORY_DEDUPE_JACCARD = env.float("MEMORY_DEDUPE_JACCARD", default=0.90)

# Dreaming: incremental long-term maintenance. DB-backed worker, no Celery.
MEMORY_DREAMING_ENABLED = env.bool("MEMORY_DREAMING_ENABLED", default=True)
MEMORY_DREAMING_MAX_MESSAGES = env.int("MEMORY_DREAMING_MAX_MESSAGES", default=25)
MEMORY_DREAMING_BATCH_USERS = env.int("MEMORY_DREAMING_BATCH_USERS", default=20)
MEMORY_DREAMING_STALE_MINUTES = env.int("MEMORY_DREAMING_STALE_MINUTES", default=30)

# Idempotent memory operation queue.
MEMORY_OPERATION_MAX_ATTEMPTS = env.int("MEMORY_OPERATION_MAX_ATTEMPTS", default=3)
MEMORY_OPERATION_STALE_MINUTES = env.int("MEMORY_OPERATION_STALE_MINUTES", default=15)
MEMORY_OPERATION_BATCH_SIZE = env.int("MEMORY_OPERATION_BATCH_SIZE", default=20)

# Hybrid retrieval (keyword + optional vector). Vector is off by default so a
# fresh install without Qdrant/embedding service keeps working on keywords.
MEMORY_VECTOR_ENABLED = env.bool("MEMORY_VECTOR_ENABLED", default=False)
MEMORY_RETRIEVAL_CANDIDATES = env.int("MEMORY_RETRIEVAL_CANDIDATES", default=40)
MEMORY_RRF_K = env.int("MEMORY_RRF_K", default=60)
MEMORY_VECTOR_SYNC_MAX_ATTEMPTS = env.int("MEMORY_VECTOR_SYNC_MAX_ATTEMPTS", default=5)
MEMORY_VECTOR_SYNC_BATCH_SIZE = env.int("MEMORY_VECTOR_SYNC_BATCH_SIZE", default=50)
MEMORY_VECTOR_SYNC_STALE_MINUTES = env.int("MEMORY_VECTOR_SYNC_STALE_MINUTES", default=15)
MEMORY_VECTOR_FAILURE_COOLDOWN_SECONDS = env.int(
    "MEMORY_VECTOR_FAILURE_COOLDOWN_SECONDS", default=60
)
MEMORY_VECTOR_MIN_SCORE = env.float("MEMORY_VECTOR_MIN_SCORE", default=0.42)
MEMORY_VECTOR_RELATIVE_MARGIN = env.float("MEMORY_VECTOR_RELATIVE_MARGIN", default=0.05)
MEMORY_QDRANT_URL = env("MEMORY_QDRANT_URL", default="http://127.0.0.1:6333")
MEMORY_QDRANT_API_KEY = env("MEMORY_QDRANT_API_KEY", default="")
MEMORY_QDRANT_COLLECTION = env("MEMORY_QDRANT_COLLECTION", default="mindflow_memory")
MEMORY_QDRANT_TIMEOUT = env.int("MEMORY_QDRANT_TIMEOUT", default=10)

# Local embedding service (OpenAI-compatible /v1/embeddings endpoint).
MEMORY_EMBEDDING_URL = env("MEMORY_EMBEDDING_URL", default="http://127.0.0.1:8123/v1")
MEMORY_EMBEDDING_MODEL = env("MEMORY_EMBEDDING_MODEL", default="bge-small-zh-v1.5")
MEMORY_EMBEDDING_DIMS = env.int("MEMORY_EMBEDDING_DIMS", default=512)
MEMORY_EMBEDDING_TIMEOUT = env.int("MEMORY_EMBEDDING_TIMEOUT", default=10)
MEMORY_EMBEDDING_BATCH_SIZE = env.int("MEMORY_EMBEDDING_BATCH_SIZE", default=16)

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
