"""Local development settings.

Never use these settings in production.
"""

from .base import *  # noqa: F401,F403

DEBUG = True
ENVIRONMENT = "development"
ALLOWED_HOSTS = ["*"]
