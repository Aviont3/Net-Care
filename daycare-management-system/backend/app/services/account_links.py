"""Single-use links that let someone choose a password.

Only a SHA-256 of a reset token is stored, so a copy of the database can't be
used to open an account. The token travels in the URL fragment (after #), which
browsers never send to a server, so it stays out of access logs.
"""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.child import Parent
from app.models.user import User
from app.services.email_service import send_email

logger = logging.getLogger(__name__)

RESET_MINUTES = 30
SETUP_HOURS = 72
INVITE_DAYS = 14


def email_enabled() -> bool:
    return (settings.EMAIL_BACKEND or "console").lower() == "sendgrid"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_password_link(user: User, lifetime: timedelta) -> str:
    """Give the user a new link, replacing any earlier one. The caller commits."""
    token = secrets.token_urlsafe(32)
    user.reset_token_hash = hash_token(token)
    user.reset_token_expires_at = datetime.utcnow() + lifetime
    return f"/reset-password#{token}"


def issue_invite(parent: Parent) -> str:
    """Give the parent a new portal invite, replacing any earlier one. The caller commits."""
    parent.invite_code = secrets.token_urlsafe(32)
    parent.invite_expires_at = datetime.utcnow() + timedelta(days=INVITE_DAYS)
    return f"/register#{parent.invite_code}"


def email_link(bind, to_email: str, template: str, first_name: str, path: str) -> bool:
    """Email a link using its own database session, so it can run after the response."""
    if not email_enabled():
        return False
    with Session(bind=bind) as db:
        result = send_email(db, to_email, template, {
            "parent_first_name": first_name,
            "account_link": settings.PUBLIC_APP_URL.rstrip("/") + path,
        })
    return result.status == "sent"
