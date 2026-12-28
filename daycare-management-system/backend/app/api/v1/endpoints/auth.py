# Authentication Endpoints (Login, Register)
# ============================================

import logging
import secrets
import threading
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.models.child import Parent
from app.schemas.auth import LoginRequest, PasswordCheck, Token, RefreshRequest, ParentActivateRequest, UserCreate, UserResponse
from app.core.client_ip import client_ip
from app.core.config import settings
from app.core.passwords import PUBLISHED_PASSWORDS, check_new_password
from app.core.security import verify_password, get_password_hash
from app.core.throttle import password_throttle
from app.dependencies import get_current_user, get_current_admin_user
from app.services import sessions

router = APIRouter()

logger = logging.getLogger(__name__)

# Checked when no account matches, so a wrong email takes as long as a wrong
# password and doesn't reveal which emails have accounts.
_NO_ACCOUNT_HASH = get_password_hash(secrets.token_urlsafe(16))
_setup_lock = threading.Lock()


def _serialize_setup(db: Session) -> None:
    """Hold a write lock so two empty-database setup calls cannot both succeed."""
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        db.execute(text("LOCK TABLE users IN EXCLUSIVE MODE"))
    elif dialect == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")


def _require_strong(password: str, email: str) -> None:
    try:
        check_new_password(password, email)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/login", response_model=Token)
async def login(login_data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Sign in. Returns an access token and a single-use refresh token."""
    ip = client_ip(request)
    password_throttle.check(login_data.email, ip)
    user = db.query(User).filter(User.email == login_data.email).first()

    matches = verify_password(login_data.password, user.password_hash if user else _NO_ACCOUNT_HASH)
    if not user or not matches:
        password_throttle.failed(login_data.email, ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account"
        )

    if settings.is_production and login_data.password in PUBLISHED_PASSWORDS:
        logger.error("Sign-in refused: user %s still has a published demo password", user.id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account needs a new password before it can sign in. Ask your administrator.",
        )

    password_throttle.succeeded(login_data.email, ip)
    return sessions.start(db, user)


@router.post("/refresh", response_model=Token)
async def refresh_token(request: RefreshRequest, db: Session = Depends(get_db)):
    """
    Swap a refresh token for a new access and refresh token. Each refresh
    token works once; using an old one again ends the session.
    """
    try:
        return sessions.refresh(db, request.refresh_token)
    except sessions.SessionInvalid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session ended. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: RefreshRequest, db: Session = Depends(get_db)):
    """End this sign-in on the server. Always succeeds, even for an old or invalid token."""
    sessions.end(db, request.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/verify-password", status_code=status.HTTP_204_NO_CONTENT)
async def verify_own_password(
    data: PasswordCheck,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Confirm the signed-in person's password, e.g. to leave kiosk mode.
    A wrong password is 403, not 401: the session itself is still good.
    """
    ip = client_ip(request)
    password_throttle.check(current_user.email, ip)
    if not verify_password(data.password, current_user.password_hash):
        password_throttle.failed(current_user.email, ip)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="That password isn't right.")
    password_throttle.succeeded(current_user.email, ip)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/setup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def initial_setup(user_data: UserCreate, request: Request, db: Session = Depends(get_db)):
    """
    One-time setup endpoint to create the first admin user.
    Only works when no users exist in the database. In production it also
    needs the server's SETUP_TOKEN in an X-Setup-Token header, so a stranger
    can't claim a freshly deployed server.
    """
    if settings.is_production:
        given = request.headers.get("X-Setup-Token") or ""
        if not settings.SETUP_TOKEN or not secrets.compare_digest(given.encode(), settings.SETUP_TOKEN.encode()):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="A valid setup token is required.")
    with _setup_lock:
        _serialize_setup(db)
        existing_users = db.query(User).count()
        if existing_users > 0:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Setup already completed. Use /register with admin credentials."
            )

        _require_strong(user_data.password, user_data.email)

        # Force first user to be admin regardless of what's submitted
        new_user = User(
            email=user_data.email,
            password_hash=get_password_hash(user_data.password),
            first_name=user_data.first_name,
            last_name=user_data.last_name,
            role="admin",
            is_active=True,
        )

        db.add(new_user)
        db.commit()
        db.refresh(new_user)

    logger.info("Initial admin user created: %s", new_user.id)

    return UserResponse(
        id=str(new_user.id),
        email=new_user.email,
        first_name=new_user.first_name,
        last_name=new_user.last_name,
        role=new_user.role,
        is_active=new_user.is_active
    )


@router.post("/parent/activate", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def activate_parent_account(
    request: ParentActivateRequest,
    db: Session = Depends(get_db),
):
    """
    Parent account activation.
    Parents use their invite code (an admin issues it) to create
    a user account with role='parent' linked to their Parent record.
    """
    # Find parent by invite code
    parent = db.query(Parent).filter(Parent.invite_code == request.invite_code).first()
    if parent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid invite code"
        )

    # No date means an invite from before invites expired.
    if not parent.invite_expires_at or parent.invite_expires_at < datetime.utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This invite has expired. Ask your center for a new one."
        )

    if parent.user_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Account already activated"
        )

    if not parent.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Parent record has no email address"
        )

    # Check if a user with this email already exists
    existing_user = db.query(User).filter(User.email == parent.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email already exists"
        )

    _require_strong(request.password, parent.email)

    # Create user account for parent
    new_user = User(
        email=parent.email,
        password_hash=get_password_hash(request.password),
        first_name=parent.first_name,
        last_name=parent.last_name,
        role="parent",
        is_active=True,
    )
    db.add(new_user)
    db.flush()

    # Link parent record to user account and clear invite code (single-use)
    parent.user_id = new_user.id
    parent.invite_code = None

    db.commit()
    db.refresh(new_user)

    logger.info("Parent account activated: %s", new_user.id)

    return UserResponse(
        id=str(new_user.id),
        email=new_user.email,
        first_name=new_user.first_name,
        last_name=new_user.last_name,
        role=new_user.role,
        is_active=new_user.is_active
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user)
):
    """Register a new user (admin only)."""
    # Check if email already exists
    existing_user = db.query(User).filter(User.email == user_data.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    _require_strong(user_data.password, user_data.email)

    # Create new user
    new_user = User(
        email=user_data.email,
        password_hash=get_password_hash(user_data.password),
        first_name=user_data.first_name,
        last_name=user_data.last_name,
        role=user_data.role
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return UserResponse(
        id=str(new_user.id),
        email=new_user.email,
        first_name=new_user.first_name,
        last_name=new_user.last_name,
        role=new_user.role,
        is_active=new_user.is_active
    )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """Get current authenticated user information"""
    return UserResponse(
        id=str(current_user.id),
        email=current_user.email,
        first_name=current_user.first_name,
        last_name=current_user.last_name,
        role=current_user.role,
        is_active=current_user.is_active
    )
