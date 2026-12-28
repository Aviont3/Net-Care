"""Sign-in sessions: issue tokens, swap refresh tokens once, sign out.

Every sign-in is a user_sessions row and both tokens carry its id ("sid").
A refresh token works once. Using an old one again means two parties hold it,
so the whole session ends and both have to sign in. A short grace period
covers two tabs refreshing at the same moment.
"""
import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token, decode_refresh_token, token_revoked
from app.models.user import User
from app.models.user_session import UserSession

logger = logging.getLogger(__name__)

REUSE_GRACE = timedelta(seconds=30)


class SessionInvalid(Exception):
    """The refresh token can't be used; the person has to sign in again."""


def _tokens(user: User, session: UserSession) -> dict:
    sid = str(session.id)
    return {
        "access_token": create_access_token({"sub": user.email, "sid": sid}),
        "refresh_token": create_refresh_token({"sub": user.email, "sid": sid}, token_id=session.current_token_id),
        "token_type": "bearer",
    }


def start(db: Session, user: User) -> dict:
    now = datetime.utcnow()
    db.query(UserSession).filter(UserSession.expires_at < now).delete(synchronize_session=False)
    session = UserSession(user_id=user.id, current_token_id=uuid.uuid4().hex,
                          expires_at=now + timedelta(days=settings.SESSION_MAX_DAYS))
    db.add(session)
    db.commit()
    db.refresh(session)
    return _tokens(user, session)


def _find(db: Session, payload: dict | None, lock: bool = False) -> UserSession | None:
    try:
        sid = uuid.UUID(str((payload or {}).get("sid")))
    except ValueError:
        return None
    query = db.query(UserSession).filter(UserSession.id == sid)
    return (query.with_for_update() if lock else query).first()


def refresh(db: Session, token: str) -> dict:
    payload = decode_refresh_token(token)
    session = _find(db, payload, lock=True)
    now = datetime.utcnow()
    if session is None or session.ended_at is not None or session.expires_at < now:
        raise SessionInvalid
    user = db.query(User).filter(User.id == session.user_id).first()
    if user is None or not user.is_active or user.email != payload.get("sub") or token_revoked(user, payload):
        raise SessionInvalid

    token_id = payload.get("jti")
    if token_id == session.current_token_id:
        session.previous_token_id, session.current_token_id = token_id, uuid.uuid4().hex
        session.rotated_at = now
        db.commit()
        db.refresh(session)
    elif not (token_id == session.previous_token_id and session.rotated_at and now - session.rotated_at <= REUSE_GRACE):
        session.ended_at = now
        db.commit()
        logger.warning("Old refresh token reused for user %s; session ended", user.id)
        raise SessionInvalid
    return _tokens(user, session)


def end(db: Session, token: str) -> None:
    session = _find(db, decode_refresh_token(token))
    if session is not None and session.ended_at is None:
        session.ended_at = datetime.utcnow()
        db.commit()


def is_open(db: Session, payload: dict) -> bool:
    """False once an access token's session has ended or passed SESSION_MAX_DAYS.

    Tokens with no session id only expire. Refresh already rejects an expired
    session; access tokens must follow the same cutoff.
    """
    if payload.get("sid") is None:
        return True
    session = _find(db, payload)
    if session is None or session.ended_at is not None:
        return False
    return session.expires_at >= datetime.utcnow()
