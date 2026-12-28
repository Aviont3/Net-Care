# Getting into an account: forgotten passwords, parent invites, staff accounts
# ============================================
# public_router is open to anyone, so it never says whether an account exists.
# admin_router hands out links that open an account, so it is admin only.

from datetime import datetime, timedelta
from typing import List, Literal, Optional
from uuid import UUID
import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.endpoints.public import SlidingWindowLimiter
from app.core.client_ip import client_ip
from app.core.passwords import check_new_password
from app.core.security import STAFF_ROLES, get_password_hash
from app.core.throttle import password_throttle
from app.database import get_db
from app.dependencies import get_current_admin_user
from app.models.audit import AuditLog
from app.models.child import Parent
from app.models.user import User
from app.services import account_links as links

public_router = APIRouter()
admin_router = APIRouter()

ForgotIpLimiter = SlidingWindowLimiter(max_per_window=10, window_seconds=3600)
ForgotAccountLimiter = SlidingWindowLimiter(max_per_window=3, window_seconds=3600)
ResetIpLimiter = SlidingWindowLimiter(max_per_window=20, window_seconds=3600)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    # Same for every address. False means this center has not turned email on.
    email_enabled: bool


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    password: str


class StaffAccount(BaseModel):
    id: UUID
    email: str
    first_name: str
    last_name: str
    role: str
    is_active: bool

    class Config:
        from_attributes = True


class StaffCreate(BaseModel):
    email: EmailStr
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    role: Literal["admin", "staff"] = "staff"

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def strip(cls, v):
        return v.strip() if isinstance(v, str) else v


class StaffUpdate(BaseModel):
    is_active: bool


class AccountLink(BaseModel):
    """A link to hand to one person. `path` is relative to the web app."""
    path: str
    expires_at: datetime
    emailed: bool
    kind: Literal["setup", "reset", "invite"]
    account: Optional[StaffAccount] = None


def _audit(db: Session, actor: User, action: str, entity_type: str, entity_id, reason: str) -> None:
    db.add(AuditLog(actor_id=actor.id, action=action, entity_type=entity_type, entity_id=entity_id, reason=reason))


# ── Public ────────────────────────────────────────────────────

@public_router.post("/forgot-password", response_model=ForgotPasswordResponse)
async def forgot_password(
    data: ForgotPasswordRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
):
    """Email a reset link. The answer is the same whether or not the account exists."""
    if not ForgotIpLimiter.allow(client_ip(request)):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again in an hour.")
    enabled = links.email_enabled()
    email = data.email.lower()
    if enabled and ForgotAccountLimiter.allow(email):
        user = db.query(User).filter(func.lower(User.email) == email, User.is_active.is_(True)).first()
        if user:
            path = links.issue_password_link(user, timedelta(minutes=links.RESET_MINUTES))
            db.commit()
            background.add_task(links.email_link, db.get_bind(), user.email, "password_reset", user.first_name, path)
    return ForgotPasswordResponse(email_enabled=enabled)


@public_router.post("/reset-password", status_code=204)
async def reset_password(data: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    """Set a new password with a link from email or from the center. Ends every open session."""
    if not ResetIpLimiter.allow(client_ip(request)):
        raise HTTPException(status_code=429, detail="Too many attempts. Please try again in an hour.")
    user = (
        db.query(User)
        .filter(User.reset_token_hash == links.hash_token(data.token), User.is_active.is_(True))
        .with_for_update()
        .first()
    )
    now = datetime.utcnow()
    if not user or not user.reset_token_expires_at or user.reset_token_expires_at < now:
        raise HTTPException(status_code=400, detail="This link has expired or was already used. Ask for a new one.")
    try:
        check_new_password(data.password, user.email)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    user.password_hash = get_password_hash(data.password)
    user.sessions_valid_after = now
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    db.commit()
    password_throttle.clear(user.email)  # wrong guesses at the old password no longer count


# ── Admin ─────────────────────────────────────────────────────

@admin_router.get("/staff", response_model=List[StaffAccount])
async def list_staff(db: Session = Depends(get_db), _: User = Depends(get_current_admin_user)):
    return (
        db.query(User).filter(User.role.in_(STAFF_ROLES))
        .order_by(User.is_active.desc(), User.first_name, User.last_name).all()
    )


def _staff_or_404(db: Session, user_id: UUID) -> User:
    user = db.query(User).filter(User.id == user_id, User.role.in_(STAFF_ROLES)).first()
    if not user:
        raise HTTPException(status_code=404, detail="Staff account not found")
    return user


@admin_router.post("/staff", response_model=AccountLink, status_code=201)
async def create_staff(
    data: StaffCreate, db: Session = Depends(get_db), admin: User = Depends(get_current_admin_user)
):
    """Add a staff account. The new person picks their own password with the link."""
    if db.query(User.id).filter(func.lower(User.email) == data.email.lower()).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(
        email=data.email.lower(), first_name=data.first_name, last_name=data.last_name, role=data.role,
        is_active=True, password_hash=get_password_hash(secrets.token_urlsafe(32)),
    )
    path = links.issue_password_link(user, timedelta(hours=links.SETUP_HOURS))
    db.add(user)
    db.flush()
    _audit(db, admin, "staff_account_created", "user", user.id, f"Added as {data.role}")
    db.commit()
    emailed = links.email_link(db.get_bind(), user.email, "account_setup", user.first_name, path)
    return AccountLink(path=path, expires_at=user.reset_token_expires_at, emailed=emailed, kind="setup",
                       account=StaffAccount.model_validate(user))


@admin_router.patch("/staff/{user_id}", response_model=StaffAccount)
async def update_staff(
    user_id: UUID, data: StaffUpdate, db: Session = Depends(get_db), admin: User = Depends(get_current_admin_user)
):
    """Turn a staff account off (signs them out) or back on."""
    user = _staff_or_404(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You can't turn off your own account.")
    if user.is_active != data.is_active:
        user.is_active = data.is_active
        user.sessions_valid_after = datetime.utcnow()
        user.reset_token_hash = None
        user.reset_token_expires_at = None
        _audit(db, admin, "staff_account_enabled" if data.is_active else "staff_account_disabled", "user", user.id,
               "Changed in Settings")
        db.commit()
    return user


@admin_router.post("/staff/{user_id}/reset-link", response_model=AccountLink)
async def staff_reset_link(
    user_id: UUID, db: Session = Depends(get_db), admin: User = Depends(get_current_admin_user)
):
    user = _staff_or_404(db, user_id)
    if not user.is_active:
        raise HTTPException(status_code=409, detail="This account is turned off. Turn it on first.")
    return _reset_link(db, admin, user)


def _reset_link(db: Session, admin: User, user: User) -> AccountLink:
    path = links.issue_password_link(user, timedelta(minutes=links.RESET_MINUTES))
    _audit(db, admin, "password_link_issued", "user", user.id, "Admin issued a password reset link")
    db.commit()
    emailed = links.email_link(db.get_bind(), user.email, "password_reset", user.first_name, path)
    return AccountLink(path=path, expires_at=user.reset_token_expires_at, emailed=emailed, kind="reset")


@admin_router.post("/parents/{parent_id}/link", response_model=AccountLink)
async def parent_link(
    parent_id: UUID, db: Session = Depends(get_db), admin: User = Depends(get_current_admin_user)
):
    """A portal invite for a parent with no account yet, or a password reset link for one who has."""
    parent = db.query(Parent).filter(Parent.id == parent_id).first()
    if not parent:
        raise HTTPException(status_code=404, detail="Parent not found")
    if parent.user_id:
        if not parent.user.is_active:
            raise HTTPException(status_code=409, detail="This parent's account is turned off.")
        return _reset_link(db, admin, parent.user)
    if not parent.email:
        raise HTTPException(status_code=409, detail="Add an email address for this parent first. They sign in with it.")
    if db.query(User.id).filter(func.lower(User.email) == parent.email.lower()).first():
        raise HTTPException(status_code=409, detail="Another account already uses this parent's email address.")
    path = links.issue_invite(parent)
    _audit(db, admin, "parent_invited", "parent", parent.id, "Admin issued a portal invite")
    db.commit()
    emailed = links.email_link(db.get_bind(), parent.email, "portal_invite", parent.first_name, path)
    return AccountLink(path=path, expires_at=parent.invite_expires_at, emailed=emailed, kind="invite")
