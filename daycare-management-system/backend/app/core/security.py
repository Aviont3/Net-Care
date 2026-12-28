# Security Utilities (Password Hashing, JWT Tokens)
# ============================================
# Fixed dependency injection for get_current_user

import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database import get_db

logger = logging.getLogger(__name__)

# OAuth2 scheme for token authentication
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a hashed password"""
    raw = plain_password.encode('utf-8')
    if len(raw) > 72:  # bcrypt's limit; no stored password is longer
        return False
    return bcrypt.checkpw(raw, hashed_password.encode('utf-8'))


def get_password_hash(password: str) -> str:
    """Hash a plain password"""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token.
    
    Args:
        data: Dictionary to encode in the token (e.g., {"sub": user_email})
        expires_delta: Optional expiration time
    
    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    # iat (float, sub-second) lets "sign out everywhere" reject older tokens.
    to_encode.update({"exp": expire, "iat": time.time()})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    
    return encoded_jwt


def create_refresh_token(data: dict, token_id: Optional[str] = None) -> str:
    """
    Create a long-lived refresh token for token rotation.
    
    Args:
        data: Dictionary to encode (e.g., {"sub": user_email})
        token_id: The session's current token id (app/services/sessions.py)
    
    Returns:
        Encoded JWT refresh token string
    """
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    # jti makes every refresh token unique, so rotation always issues a new
    # token even when two are minted in the same second.
    to_encode.update({"exp": expire, "type": "refresh", "jti": token_id or uuid.uuid4().hex, "iat": time.time()})
    
    secret = settings.REFRESH_SECRET_KEY or settings.SECRET_KEY
    encoded_jwt = jwt.encode(to_encode, secret, algorithm=settings.ALGORITHM)
    return encoded_jwt


def decode_refresh_token(token: str) -> Optional[dict]:
    """Decode and verify a refresh token."""
    try:
        secret = settings.REFRESH_SECRET_KEY or settings.SECRET_KEY
        payload = jwt.decode(token, secret, algorithms=[settings.ALGORITHM])
        if payload.get("type") != "refresh":
            return None
        return payload
    except jwt.PyJWTError:
        return None


def decode_access_token(token: str) -> Optional[dict]:
    """
    Decode and verify a JWT token.

    Args:
        token: JWT token string

    Returns:
        Decoded token payload or None if invalid
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except jwt.PyJWTError:
        return None
    # A long-lived refresh token must not work as an access token.
    if payload.get("type") == "refresh":
        return None
    return payload


def token_revoked(user, payload: dict) -> bool:
    """
    True when the token was issued before the user's sessions were revoked
    (User.sessions_valid_after, set e.g. on a custody change, #26). Tokens
    without an iat claim predate this check and count as revoked too.
    """
    cutoff = getattr(user, "sessions_valid_after", None)
    if cutoff is None:
        return False
    issued = payload.get("iat") or 0
    return float(issued) < cutoff.replace(tzinfo=timezone.utc).timestamp()


async def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    """
    Get the current authenticated user from the JWT token.

    Args:
        token: JWT token from Authorization header
        db: Database session

    Returns:
        User object

    Raises:
        HTTPException: If token is invalid or user not found
    """
    from app.models.user import User

    logger.debug("get_current_user called")

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = decode_access_token(token)
    if payload is None:
        logger.warning("Invalid token - payload decode failed")
        raise credentials_exception

    email: str = payload.get("sub")
    if email is None:
        logger.warning("Token contains no subject claim")
        raise credentials_exception

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        logger.warning("User not found for email in token")
        raise credentials_exception

    if token_revoked(user, payload):
        logger.warning("Revoked session token used for: %s", email)
        raise credentials_exception

    from app.services import sessions

    if not sessions.is_open(db, payload):
        logger.warning("Signed-out session token used for: %s", email)
        raise credentials_exception

    if not user.is_active:
        logger.warning("Inactive user attempted access: %s", email)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )

    # Read by AccessLogMiddleware (#31) to record who touched which record.
    request.state.access_user_id = user.id
    request.state.access_user_role = user.role
    logger.debug("Authentication successful for: %s", email)
    return user


# ============================================
# Role-based access control
# ============================================
# Deny by default: only roles listed here may use staff endpoints.
# Parents reach their own data only through /parent/* (parent_portal.py).
STAFF_ROLES = ("admin", "staff")


async def require_staff(current_user=Depends(get_current_user)):
    """
    Allow only staff or admin users. Parent (or any unknown role) tokens get 403.

    Applied at router level in app/api/v1/router.py to every router except
    /auth and /parent, so a new staff endpoint is protected without extra code.
    """
    if current_user.role not in STAFF_ROLES:
        logger.warning(
            "Role '%s' denied access to staff-only endpoint", current_user.role
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff or admin access required",
        )
    return current_user


async def require_parent(current_user=Depends(get_current_user)):
    """Allow only parent users (used by the /parent portal)."""
    if current_user.role != "parent":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Parent access only",
        )
    return current_user
