"""
Parent Communication (#39)
==========================
Shared rules for the center calendar, planned absences, alerts and messaging.

Privacy (follows #26): a parent sees calendar items, absences and message
threads only for children whose guardian link allows portal access
(custody.portal_allowed). A guardian whose only links are revoked receives no
alerts or emails at all.
"""
from datetime import date, datetime, timedelta
from typing import Dict, Iterable, List, Optional, Set, Tuple
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.child import Child, ChildParent, Parent
from app.models.communication import Announcement, CenterEvent, ChildAbsence
from app.models.user import User
from app.services.custody import portal_allowed
from app.services.email_service import send_email

EVENT_TYPES = ("holiday", "closure", "early_closure", "field_trip", "event")
CLOSED_TYPES = ("holiday", "closure")
ABSENCE_REASONS = ("sick", "vacation", "appointment", "family", "other")
ANNOUNCEMENT_CATEGORIES = ("general", "closure", "event", "reminder", "emergency")
ANNOUNCEMENT_PRIORITIES = ("low", "normal", "high", "urgent")
TRANSPORT_OPTIONS = ("daycare_van", "school_bus", "parent", "walks", "other")
MAX_ABSENCE_DAYS = 60


def daterange(start: date, end: date) -> Iterable[date]:
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


# ── Center events ────────────────────────────────────────────────────────

def events_between(db: Session, start: date, end: date) -> List[CenterEvent]:
    return (
        db.query(CenterEvent)
        .filter(CenterEvent.is_active == True,  # noqa: E712
                CenterEvent.start_date <= end, CenterEvent.end_date >= start)
        .order_by(CenterEvent.start_date, CenterEvent.start_time)
        .all()
    )


def closed_dates(db: Session, start: date, end: date) -> Set[date]:
    """Days the center is closed for a holiday or closure."""
    out: Set[date] = set()
    for ev in events_between(db, start, end):
        if ev.event_type in CLOSED_TYPES:
            out.update(d for d in daterange(max(ev.start_date, start), min(ev.end_date, end)))
    return out


def event_dict(ev: CenterEvent) -> dict:
    return {
        "id": str(ev.id),
        "title": ev.title,
        "description": ev.description,
        "event_type": ev.event_type,
        "start_date": ev.start_date.isoformat(),
        "end_date": ev.end_date.isoformat(),
        "start_time": ev.start_time.strftime("%H:%M") if ev.start_time else None,
        "end_time": ev.end_time.strftime("%H:%M") if ev.end_time else None,
        "location": ev.location,
        "closed": ev.event_type in CLOSED_TYPES,
    }


# ── Absences ─────────────────────────────────────────────────────────────

def absences_between(db: Session, start: date, end: date, child_ids: Optional[Iterable[UUID]] = None) -> List[ChildAbsence]:
    q = db.query(ChildAbsence).filter(
        ChildAbsence.status == "active",
        ChildAbsence.start_date <= end, ChildAbsence.end_date >= start,
    )
    if child_ids is not None:
        ids = list(child_ids)
        if not ids:
            return []
        q = q.filter(ChildAbsence.child_id.in_(ids))
    return q.order_by(ChildAbsence.start_date).all()


def absent_children_by_day(db: Session, start: date, end: date, child_ids=None) -> Dict[date, Set[UUID]]:
    out: Dict[date, Set[UUID]] = {}
    for a in absences_between(db, start, end, child_ids):
        for d in daterange(max(a.start_date, start), min(a.end_date, end)):
            out.setdefault(d, set()).add(a.child_id)
    return out


def absence_dict(a: ChildAbsence, child: Optional[Child] = None, reporter: Optional[str] = None) -> dict:
    return {
        "id": str(a.id),
        "child_id": str(a.child_id),
        "child_name": f"{child.first_name} {child.last_name}" if child else None,
        "start_date": a.start_date.isoformat(),
        "end_date": a.end_date.isoformat(),
        "reason": a.reason,
        "note": a.note,
        "reported_by_role": a.reported_by_role,
        "reported_by": reporter,
        "status": a.status,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def validate_absence_dates(start: date, end: date, allow_past_days: int) -> Optional[str]:
    if end < start:
        return "End date must be on or after the start date."
    if (end - start).days + 1 > MAX_ABSENCE_DAYS:
        return f"An absence can cover at most {MAX_ABSENCE_DAYS} days."
    if start < date.today() - timedelta(days=allow_past_days):
        return "That date is too far in the past."
    return None


# ── Recipients ───────────────────────────────────────────────────────────

def visible_links(db: Session, parent_ids: Iterable[UUID]) -> List[ChildParent]:
    ids = list(parent_ids)
    if not ids:
        return []
    rows = (
        db.query(ChildParent)
        .join(Child, Child.id == ChildParent.child_id)
        .filter(ChildParent.parent_id.in_(ids), Child.is_active == True)  # noqa: E712
        .all()
    )
    return [cp for cp in rows if portal_allowed(cp)]


def announcement_recipients(db: Session) -> List[Tuple[str, str]]:
    """
    (email, first_name) of every guardian with portal access to at least one
    active child, one entry per email address.
    """
    seen: Dict[str, str] = {}
    parents = db.query(Parent).all()
    allowed = {cp.parent_id for cp in visible_links(db, [p.id for p in parents])}
    for p in parents:
        if p.id not in allowed:
            continue
        email = (p.email or "").strip()
        if not email and p.user_id:
            user = db.get(User, p.user_id)
            email = (user.email if user else "") or ""
        if email and email.lower() not in seen:
            seen[email.lower()] = p.first_name
    return [(e, n) for e, n in seen.items()]


def portal_link(path: str = "/parent") -> str:
    return (settings.PUBLIC_APP_URL or settings.FRONTEND_URL or "").rstrip("/") + path


def email_announcement(db: Session, ann: Announcement) -> int:
    """Email an alert to every eligible guardian. Returns how many were sent or logged."""
    sent = 0
    for email, first_name in announcement_recipients(db):
        result = send_email(db, email, "center_announcement", {
            "parent_first_name": first_name,
            "announcement_title": ann.title,
            "announcement_body": ann.content,
            "portal_link": portal_link(),
        })
        if result.status in ("sent", "logged"):
            sent += 1
    ann.emailed_at = datetime.utcnow()
    ann.email_count = sent
    db.commit()
    return sent


def parent_email(db: Session, parent: Parent) -> Optional[str]:
    if parent.email:
        return parent.email
    if parent.user_id:
        user = db.get(User, parent.user_id)
        return user.email if user else None
    return None


def notify_center(db: Session, key: str, context: dict) -> None:
    """Email the center inbox (DAYCARE_EMAIL) when one is configured."""
    to = (settings.DAYCARE_EMAIL or "").strip()
    if to:
        send_email(db, to, key, {**context, "inbox_link": (settings.FRONTEND_URL or "").rstrip("/") + "/messages"})


def active_announcements_q(db: Session, today: Optional[date] = None):
    today = today or date.today()
    return db.query(Announcement).filter(
        Announcement.is_active == True,  # noqa: E712
        Announcement.announcement_date <= today,
        or_(Announcement.expires_on.is_(None), Announcement.expires_on >= today),
    )
