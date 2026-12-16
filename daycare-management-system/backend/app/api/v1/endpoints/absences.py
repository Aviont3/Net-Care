# Planned absences (#39), staff side
# ============================================
# Staff see every reported absence and can record one for a family
# (for example when a parent calls in). Parents report their own through
# /parent/absences.

from datetime import date, datetime, timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.child import Child
from app.models.communication import ChildAbsence
from app.models.user import User
from app.services.family_comms import ABSENCE_REASONS, absence_dict, absences_between, validate_absence_dates

router = APIRouter()


class AbsenceIn(BaseModel):
    child_id: UUID
    start_date: date
    end_date: Optional[date] = None
    reason: str
    note: Optional[str] = Field(None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _reason(cls, v):
        if v not in ABSENCE_REASONS:
            raise ValueError(f"reason must be one of {', '.join(ABSENCE_REASONS)}")
        return v


def _names(db: Session, absences):
    child_ids = {a.child_id for a in absences}
    user_ids = {a.reported_by for a in absences}
    children = {c.id: c for c in db.query(Child).filter(Child.id.in_(child_ids)).all()} if child_ids else {}
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}
    return children, users


def _out(db: Session, absences):
    children, users = _names(db, absences)
    out = []
    for a in absences:
        u = users.get(a.reported_by)
        out.append(absence_dict(a, children.get(a.child_id), f"{u.first_name} {u.last_name}" if u else None))
    return out


@router.get("/")
async def list_absences(
    start: date = Query(None),
    end: date = Query(None),
    child_id: Optional[UUID] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Active absences overlapping start..end (default: today through 30 days out)."""
    start = start or date.today()
    end = end or start + timedelta(days=30)
    if end < start or (end - start).days > 400:
        raise HTTPException(status_code=422, detail="Pick a range of at most 400 days")
    return _out(db, absences_between(db, start, end, [child_id] if child_id else None))


@router.get("/today")
async def absences_today(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    today = date.today()
    return _out(db, absences_between(db, today, today))


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_absence(
    body: AbsenceIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record an absence for a family, for example when a parent calls in."""
    child = db.get(Child, body.child_id)
    if child is None:
        raise HTTPException(status_code=404, detail="Child not found")
    end = body.end_date or body.start_date
    err = validate_absence_dates(body.start_date, end, allow_past_days=31)
    if err:
        raise HTTPException(status_code=422, detail=err)
    a = ChildAbsence(
        child_id=child.id, start_date=body.start_date, end_date=end, reason=body.reason, note=body.note,
        reported_by=current_user.id, reported_by_role=current_user.role,
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    return _out(db, [a])[0]


@router.delete("/{absence_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_absence(
    absence_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = db.get(ChildAbsence, absence_id)
    if a is None or a.status != "active":
        raise HTTPException(status_code=404, detail="Absence not found")
    a.status = "cancelled"
    a.cancelled_at = datetime.utcnow()
    a.cancelled_by = current_user.id
    db.commit()
