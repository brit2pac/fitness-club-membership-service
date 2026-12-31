"""Настройки для pytest: только тестовый ключ, остальное как в club.settings."""

import os

os.environ.setdefault(
    "DJANGO_SECRET_KEY", "test-only-secret-key-not-for-use-0123456789"
)

from club.settings import *  # noqa: E402,F401,F403
