# QR Check-in Code Endpoints (issue #34)
# ============================================
# Each guardian (Parent row) gets a unique, unguessable code. The parent
# portal shows it as a QR code; the kiosk scans it and gets back that
# family's children so staff or the parent can check them in or out.

import secrets
from datetime import date
from typing import List, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.child import Child, ChildParent, Parent
from app.services.custody import pickup_alert, pickup_allowed
from app.models.daily_operations import Attendance
from app.models.user import User

from app.api.v1.endpoints.parent_portal import _get_parent_records

router = APIRouter()

QR_PREFIX = "NETCARE:"


def _new_code(db: Session) -> str:
    while True:
        code = secrets.token_urlsafe(18)
        if not db.query(Parent).filter(Parent.checkin_code == code).first():
            return code


class CheckinCodeResponse(BaseModel):
    parent_id: UUID
    parent_name: str
    code: str
    qr_payload: str


class ScanRequest(BaseModel):
    code: str = Field(..., min_length=8, max_length=200)


class FamilyChild(BaseModel):
    id: UUID
    first_name: str
    last_name: str
    status: Literal["not_checked_in", "checked_in", "checked_out"]
    attendance_id: Optional[UUID] = None
    pickup_allowed: bool = True       # custody-first check (#26)
    access_level: str = "full"        # full, joint, restricted, revoked
    alert: Optional[str] = None       # front-desk warning for this guardian


class ScanResponse(BaseModel):
    parent_id: UUID
    parent_name: str
    children: List[FamilyChild]


def _response(parent: Parent) -> CheckinCodeResponse:
    return CheckinCodeResponse(
        parent_id=parent.id,
        parent_name=f"{parent.first_name} {parent.last_name}",
        code=parent.checkin_code,
        qr_payload=f"{QR_PREFIX}{parent.checkin_code}",
    )


@router.get("/me", response_model=CheckinCodeResponse)
async def get_my_checkin_code(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Parent portal: return this guardian's QR check-in code, creating it on first use."""
    if current_user.role != "parent":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Parent access only")
    # Match by account link, not the non-unique email (see parent_portal).
    records = _get_parent_records(db, current_user)
    parent = records[0] if records else None
    if not parent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No parent profile found for this account")
    if not parent.checkin_code:
        parent.checkin_code = _new_code(db)
        db.commit()
        db.refresh(parent)
    return _response(parent)


@router.post("/parents/{parent_id}/rotate", response_model=CheckinCodeResponse)
async def rotate_checkin_code(
    parent_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Admin: issue a new code for a guardian (e.g. lost phone). The old QR stops working."""
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can rotate codes")
    parent = db.query(Parent).filter(Parent.id == parent_id).first()
    if not parent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent not found")
    parent.checkin_code = _new_code(db)
    db.commit()
    db.refresh(parent)
    return _response(parent)


@router.post("/scan", response_model=ScanResponse)
async def scan_checkin_code(
    data: ScanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Kiosk: resolve a scanned QR to the guardian and their children's status today."""
    if current_user.role not in ("admin", "staff"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Kiosk access requires a staff account")

    code = data.code.strip()
    if code.startswith(QR_PREFIX):
        code = code[len(QR_PREFIX):]
    parent = db.query(Parent).filter(Parent.checkin_code == code).first() if code else None
    if not parent:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="QR code not recognized. Use manual check-in.")

    links = {cp.child_id: cp for cp in db.query(ChildParent).filter(ChildParent.parent_id == parent.id).all()}
    child_ids = list(links)
    children = (
        db.query(Child)
        .filter(Child.id.in_(child_ids), Child.is_active == True)  # noqa: E712
        .order_by(Child.first_name)
        .all()
    )
    today = {
        a.child_id: a
        for a in db.query(Attendance).filter(
            Attendance.child_id.in_(child_ids), Attendance.attendance_date == date.today()
        ).all()
    }

    family = []
    for c in children:
        a = today.get(c.id)
        state = "not_checked_in" if not a else ("checked_out" if a.check_out_time else "checked_in")
        family.append(FamilyChild(id=c.id, first_name=c.first_name, last_name=c.last_name,
                                  status=state, attendance_id=a.id if a else None,
                                  pickup_allowed=pickup_allowed(links[c.id]), alert=pickup_alert(links[c.id]),
                                  access_level=links[c.id].access_level or "full"))

    return ScanResponse(parent_id=parent.id, parent_name=f"{parent.first_name} {parent.last_name}", children=family)
