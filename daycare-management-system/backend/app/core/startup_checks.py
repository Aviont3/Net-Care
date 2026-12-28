"""Refuse to run a production server with a signing key other people know.

Sign-in tokens are only as secret as SECRET_KEY: anyone who has it can write
themselves an admin token. The sample values are public in this repository.
"""
import logging

logger = logging.getLogger(__name__)

MIN_KEY_LENGTH = 32
_PLACEHOLDER_MARKS = ("your-", "your_", "changeme", "change-me", "secret-key", "example", "ci-only")


def weak_key(value: str) -> bool:
    lowered = (value or "").lower()
    return len(lowered) < MIN_KEY_LENGTH or len(set(lowered)) < 10 or any(m in lowered for m in _PLACEHOLDER_MARKS)


def check_settings(settings) -> None:
    if not settings.is_production:
        return
    how = 'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
    if weak_key(settings.SECRET_KEY):
        raise RuntimeError(f"SECRET_KEY is a sample value or too short for production. {how}")
    if settings.REFRESH_SECRET_KEY and weak_key(settings.REFRESH_SECRET_KEY):
        raise RuntimeError(f"REFRESH_SECRET_KEY is a sample value or too short for production. {how}")
    if not settings.REFRESH_SECRET_KEY:
        logger.warning("REFRESH_SECRET_KEY is not set; SECRET_KEY signs refresh tokens too")
    if any("localhost" in o or "127.0.0.1" in o for o in settings.BACKEND_CORS_ORIGINS):
        logger.warning("BACKEND_CORS_ORIGINS still allows localhost; set it to the real site address")
