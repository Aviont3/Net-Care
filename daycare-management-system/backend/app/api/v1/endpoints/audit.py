# Access Audit Endpoints (#31)
# ============================================
# Director-only views of who opened which records, a manual anomaly scan, and
# "sign out everywhere" for an account. Routed under /audit with STAFF_ONLY;
# every handler also requires the admin role.

from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.audit import AccessLog, AuditLog
from app.models.user import User
from app.services.access_monitor import access_summary, purge_old_access_logs, scan_access

router = APIRouter()


def _require_director(user: User):
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the director can view the access log")


class AccessLogEntry(BaseModel):
    id: UUID
    created_at: datetime
    user_id: Optional[UUID]
    user_name: Optional[str]
    role: Optional[str]
    method: str
    path: str
    status_code: int
    child_id: Optional[UUID]
    is_sensitive: bool
    ip_address: Optional[str]


class AccountSummary(BaseModel):
    user_id: UUID
    user_name: str
    requests: int
    children: int
    last_seen: datetime


class AccessLogResponse(BaseModel):
    entries: List[AccessLogEntry]
    accounts: List[AccountSummary]


class ScanResult(BaseModel):
    alerts_created: int
    alerts: List[str]
    logs_purged: int


@router.get("/access-log", response_model=AccessLogResponse)
def access_log(
    user_id: Optional[UUID] = None,
    child_id: Optional[UUID] = None,
    sensitive_only: bool = False,
    days: int = Query(7, ge=1, le=1095),
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Who opened what, newest first. Filter by account, child or sensitive records."""
    _require_director(current_user)
    since = datetime.utcnow() - timedelta(days=days)

    q = db.query(AccessLog).filter(AccessLog.created_at >= since)
    if user_id:
        q = q.filter(AccessLog.user_id == user_id)
    if child_id:
        q = q.filter(AccessLog.child_id == child_id)
    if sensitive_only:
        q = q.filter(AccessLog.is_sensitive.is_(True))
    rows = q.order_by(AccessLog.created_at.desc()).limit(limit).all()

    summary = access_summary(db, since)
    ids = {r.user_id for r in rows if r.user_id} | {s["user_id"] for s in summary}
    names = {
        u.id: f"{u.first_name} {u.last_name}"
        for u in db.query(User).filter(User.id.in_(ids)).all()
    } if ids else {}

    return AccessLogResponse(
        entries=[
            AccessLogEntry(
                id=r.id, created_at=r.created_at, user_id=r.user_id, user_name=names.get(r.user_id),
                role=r.role, method=r.method, path=r.path, status_code=r.status_code,
                child_id=r.child_id, is_sensitive=r.is_sensitive, ip_address=r.ip_address,
            )
            for r in rows
        ],
        accounts=sorted(
            (
                AccountSummary(user_name=names.get(s["user_id"], "Unknown account"), **s)
                for s in summary
            ),
            key=lambda a: a.requests,
            reverse=True,
        ),
    )


@router.post("/access-log/scan", response_model=ScanResult)
def run_scan(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run the bulk-access and off-hours checks now, and purge logs past retention."""
    _require_director(current_user)
    alerts = scan_access(db)
    purged = purge_old_access_logs(db)
    return ScanResult(alerts_created=len(alerts), alerts=[a.description for a in alerts], logs_purged=purged)


@router.post("/users/{user_id}/sign-out-everywhere", status_code=status.HTTP_204_NO_CONTENT)
def sign_out_everywhere(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """End every session for a staff account, e.g. a lost phone or a departing employee."""
    _require_director(current_user)
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found")
    user.sessions_valid_after = datetime.utcnow()
    db.add(AuditLog(
        actor_id=current_user.id,
        action="sign_out_everywhere",
        entity_type="user",
        entity_id=user.id,
        reason="Director ended all sessions",
    ))
    db.commit()
