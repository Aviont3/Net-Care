# Parent portal: calendar, absences, alerts, messages, school info (#39)
# ============================================
# Mounted under /parent with PARENT_ONLY. Every query is scoped to the
# children this account may see (custody-first, #26): a revoked guardian link
# hides that child's absences, calendar entries and conversations.

import calendar as cal
from datetime import date, datetime, time
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.endpoints.messages import mark_read, thread_detail, thread_summary
from app.api.v1.endpoints.parent_portal import _get_parent_children, _get_parent_records, _verify_child_access
from app.core.security import get_current_user
from app.database import get_db
from app.models.child import ChildParent
from app.models.communication import Announcement, AnnouncementRead, ChildAbsence, Message, MessageThread
from app.models.daily_operations import Attendance
from app.models.user import User
from app.services import push
from app.services.family_comms import (
    ABSENCE_REASONS, TRANSPORT_OPTIONS, absence_dict, absences_between, active_announcements_q, event_dict,
    events_between, notify_center, validate_absence_dates,
)

router = APIRouter()


# ── School info ──────────────────────────────────────────────────────────

SCHOOL_FIELDS = (
    "school_name", "school_grade", "school_teacher", "school_phone", "school_address",
    "school_start_time", "school_dismissal_time", "school_transport", "school_notes",
)


def school_dict(child) -> dict:
    out = {}
    for f in SCHOOL_FIELDS:
        v = getattr(child, f, None)
        out[f] = v.strftime("%H:%M") if isinstance(v, time) else v
    return out


class SchoolUpdate(BaseModel):
    school_name: Optional[str] = Field(None, max_length=255)
    school_grade: Optional[str] = Field(None, max_length=50)
    school_teacher: Optional[str] = Field(None, max_length=255)
    school_phone: Optional[str] = Field(None, max_length=20)
    school_address: Optional[str] = Field(None, max_length=255)
    school_start_time: Optional[time] = None
    school_dismissal_time: Optional[time] = None
    school_transport: Optional[str] = None
    school_notes: Optional[str] = Field(None, max_length=2000)

    @field_validator("school_transport")
    @classmethod
    def _transport(cls, v):
        if v and v not in TRANSPORT_OPTIONS:
            raise ValueError(f"school_transport must be one of {', '.join(TRANSPORT_OPTIONS)}")
        return v or None


def _link_for(db: Session, user: User, child_id: UUID) -> Optional[ChildParent]:
    parent_ids = [p.id for p in _get_parent_records(db, user)]
    if not parent_ids:
        return None
    return db.query(ChildParent).filter(ChildParent.parent_id.in_(parent_ids), ChildParent.child_id == child_id).first()


@router.get("/children/{child_id}/school")
async def get_school(child_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    child = _verify_child_access(db, current_user, child_id)
    return school_dict(child)


@router.put("/children/{child_id}/school")
async def update_school(
    child_id: UUID, body: SchoolUpdate,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """Guardians with full or joint access keep their child's school details current."""
    child = _verify_child_access(db, current_user, child_id)
    link = _link_for(db, current_user, child_id)
    if link is None or (link.access_level or "full") not in ("full", "joint"):
        raise HTTPException(status_code=403, detail="Ask the center to update school details")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(child, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    db.refresh(child)
    return school_dict(child)


# ── Calendar ─────────────────────────────────────────────────────────────

@router.get("/calendar")
async def parent_calendar(
    year: int = Query(..., ge=2020, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    The month for this family: center events (holidays, closures, field trips,
    events), their own children's reported absences and the days each child
    attended.
    """
    children = _get_parent_children(db, current_user)
    ids = [c.id for c in children]
    names = {c.id: c.first_name for c in children}
    start = date(year, month, 1)
    end = date(year, month, cal.monthrange(year, month)[1])

    attended = []
    if ids:
        for child_id, day in (
            db.query(Attendance.child_id, Attendance.attendance_date)
            .filter(Attendance.child_id.in_(ids), Attendance.attendance_date >= start, Attendance.attendance_date <= end)
            .all()
        ):
            attended.append({"child_id": str(child_id), "child_name": names.get(child_id), "date": day.isoformat()})

    return {
        "year": year,
        "month": month,
        "children": [{"id": str(c.id), "first_name": c.first_name} for c in children],
        "events": [event_dict(e) for e in events_between(db, start, end)],
        "absences": [absence_dict(a, next(c for c in children if c.id == a.child_id))
                     for a in absences_between(db, start, end, ids)],
        "attendance": attended,
    }


# ── Absences ─────────────────────────────────────────────────────────────

class ParentAbsenceIn(BaseModel):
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


@router.get("/absences")
async def list_my_absences(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """This family's absences from today on."""
    children = _get_parent_children(db, current_user)
    by_id = {c.id: c for c in children}
    today = date.today()
    rows = absences_between(db, today, date(today.year + 2, 12, 31), list(by_id))
    return [absence_dict(a, by_id.get(a.child_id)) for a in rows]


@router.post("/absences", status_code=status.HTTP_201_CREATED)
async def report_absence(
    body: ParentAbsenceIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """Tell the center a child won't be coming."""
    child = _verify_child_access(db, current_user, body.child_id)
    end = body.end_date or body.start_date
    err = validate_absence_dates(body.start_date, end, allow_past_days=0)
    if err:
        raise HTTPException(status_code=422, detail=err)
    a = ChildAbsence(
        child_id=child.id, start_date=body.start_date, end_date=end, reason=body.reason,
        note=(body.note or "").strip() or None, reported_by=current_user.id, reported_by_role="parent",
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    dates = a.start_date.strftime("%b %-d") + ("" if a.end_date == a.start_date else " to " + a.end_date.strftime("%b %-d"))
    push.absence_to_staff(db, child, dates, a.reason)
    notify_center(db, "absence_reported_center", {
        "parent_name": f"{current_user.first_name} {current_user.last_name}",
        "child_first_name": child.first_name, "absence_dates": dates, "absence_reason": a.reason,
    })
    return absence_dict(a, child)


@router.delete("/absences/{absence_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_my_absence(absence_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Plans changed: the child is coming after all. Past days stay on record."""
    a = db.get(ChildAbsence, absence_id)
    visible = {c.id for c in _get_parent_children(db, current_user)}
    if a is None or a.status != "active" or a.child_id not in visible:
        raise HTTPException(status_code=404, detail="Absence not found")
    if a.end_date < date.today():
        raise HTTPException(status_code=409, detail="This absence is already over")
    a.status = "cancelled"
    a.cancelled_at = datetime.utcnow()
    a.cancelled_by = current_user.id
    db.commit()


# ── Alerts ───────────────────────────────────────────────────────────────

def _require_family(db: Session, user: User):
    """Alerts are for guardians with portal access to at least one child."""
    children = _get_parent_children(db, user)
    if not children:
        raise HTTPException(status_code=404, detail="No children linked to this account")
    return children


@router.get("/announcements")
async def my_announcements(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_family(db, current_user)
    rows = active_announcements_q(db).order_by(Announcement.announcement_date.desc(), Announcement.created_at.desc()).limit(50).all()
    read = {r for (r,) in db.query(AnnouncementRead.announcement_id).filter(AnnouncementRead.user_id == current_user.id).all()}
    return [
        {
            "id": str(a.id), "title": a.title, "content": a.content, "category": a.category,
            "priority": a.priority, "announcement_date": a.announcement_date.isoformat(),
            "expires_on": a.expires_on.isoformat() if a.expires_on else None, "read": a.id in read,
        }
        for a in rows
    ]


@router.post("/announcements/{announcement_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_announcement_read(announcement_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_family(db, current_user)
    a = active_announcements_q(db).filter(Announcement.id == announcement_id).first()
    if a is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    exists = db.query(AnnouncementRead).filter(
        AnnouncementRead.announcement_id == a.id, AnnouncementRead.user_id == current_user.id).first()
    if not exists:
        db.add(AnnouncementRead(announcement_id=a.id, user_id=current_user.id, read_at=datetime.utcnow()))
        db.commit()


# ── Messages ─────────────────────────────────────────────────────────────

class ParentThreadIn(BaseModel):
    subject: str = Field(..., min_length=1, max_length=255)
    body: str = Field(..., min_length=1, max_length=5000)
    child_id: Optional[UUID] = None


class ParentReplyIn(BaseModel):
    body: str = Field(..., min_length=1, max_length=5000)


def _my_threads_q(db: Session, user: User):
    parent_ids = [p.id for p in _get_parent_records(db, user)]
    visible = [c.id for c in _get_parent_children(db, user)]
    q = db.query(MessageThread).filter(MessageThread.parent_id.in_(parent_ids or [None]))
    # A conversation about a child this guardian can no longer see is hidden.
    return q.filter((MessageThread.child_id.is_(None)) | (MessageThread.child_id.in_(visible or [None])))


def _my_thread(db: Session, user: User, thread_id: UUID) -> MessageThread:
    t = _my_threads_q(db, user).filter(MessageThread.id == thread_id).first()
    if t is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return t


@router.get("/messages/threads")
async def my_threads(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    children = {c.id: c for c in _get_parent_children(db, current_user)}
    threads = _my_threads_q(db, current_user).order_by(MessageThread.last_message_at.desc()).all()
    return [thread_summary(t, None, children.get(t.child_id), True) for t in threads]


@router.get("/messages/threads/{thread_id}")
async def my_thread(thread_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    t = _my_thread(db, current_user, thread_id)
    mark_read(db, t, reader_is_parent=True)
    return thread_detail(db, t, for_parent=True)


@router.post("/messages/threads", status_code=status.HTTP_201_CREATED)
async def new_thread(body: ParentThreadIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Start a conversation with the center."""
    children = _require_family(db, current_user)
    child = _verify_child_access(db, current_user, body.child_id) if body.child_id else None
    if child is not None:
        link = _link_for(db, current_user, child.id)
        parent_id = link.parent_id
    else:
        # The account's Parent record linked to a child it may see.
        visible = {c.id for c in children}
        records = _get_parent_records(db, current_user)
        parent_id = next(
            (cp.parent_id for cp in db.query(ChildParent).filter(ChildParent.parent_id.in_([p.id for p in records])).all()
             if cp.child_id in visible),
            records[0].id,
        )
    now = datetime.utcnow()
    t = MessageThread(parent_id=parent_id, child_id=child.id if child else None, subject=body.subject.strip(),
                      last_message_at=now, staff_unread=True, parent_unread=False)
    db.add(t)
    db.flush()
    db.add(Message(thread_id=t.id, sender_id=current_user.id, sender_role="parent", body=body.body.strip()))
    db.commit()
    db.refresh(t)
    push.message_to_staff(db, f"{current_user.first_name} {current_user.last_name}", t.id)
    notify_center(db, "new_message_center", {
        "parent_name": f"{current_user.first_name} {current_user.last_name}", "thread_subject": t.subject,
    })
    return thread_detail(db, t, for_parent=True)


@router.post("/messages/threads/{thread_id}/messages", status_code=status.HTTP_201_CREATED)
async def reply_thread(
    thread_id: UUID, body: ParentReplyIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    t = _my_thread(db, current_user, thread_id)
    db.add(Message(thread_id=t.id, sender_id=current_user.id, sender_role="parent", body=body.body.strip()))
    t.last_message_at = datetime.utcnow()
    t.staff_unread = True
    t.parent_unread = False
    t.status = "open"
    db.commit()
    db.refresh(t)
    push.message_to_staff(db, f"{current_user.first_name} {current_user.last_name}", t.id)
    notify_center(db, "new_message_center", {
        "parent_name": f"{current_user.first_name} {current_user.last_name}", "thread_subject": t.subject,
    })
    return thread_detail(db, t, for_parent=True)


# ── Badges ───────────────────────────────────────────────────────────────

@router.get("/unread")
async def unread(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Counts for the portal's tab badges."""
    children = _get_parent_children(db, current_user)
    if not children:
        return {"announcements": 0, "messages": 0}
    read = db.query(AnnouncementRead.announcement_id).filter(AnnouncementRead.user_id == current_user.id)
    ann = active_announcements_q(db).filter(~Announcement.id.in_(read)).count()
    msgs = _my_threads_q(db, current_user).filter(MessageThread.parent_unread == True).count()  # noqa: E712
    return {"announcements": ann, "messages": msgs}
