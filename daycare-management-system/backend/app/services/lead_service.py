"""Lead pipeline logic for the enrollment CRM (issue #43, PR 2).

Kept out of the endpoints so the public form, staff screens and the daily
job (PR 3) share one set of rules:

  - Every change writes a LeadEvent, so the timeline doubles as an audit log.
  - Emails go through email_service and never block the action.
  - "offered" and "enrolled" are reached only through offers and conversion
    (PRs 3 and 4), never by dragging a card.
"""

import json
import secrets
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enrollment_crm import AgeGroup, Lead, LeadChild, LeadEvent
from app.models.user import User
from app.services import email_service

STAGE_LABELS = {
    "inquiry": "Inquiry",
    "tour": "Tour",
    "applied": "Applied",
    "waitlisted": "Waitlisted",
    "offered": "Offered",
    "enrolled": "Enrolled",
    "lost": "Lost",
}
LOCKED_STAGES = ("offered", "enrolled")


class PipelineError(Exception):
    """A pipeline rule was broken; the message is safe to show staff."""


def now() -> datetime:
    return datetime.utcnow()


def status_link(lead: Lead) -> str:
    return f"{settings.PUBLIC_APP_URL.rstrip('/')}/waitlist/status/{lead.status_token}"


def log_event(db: Session, lead: Lead, type_: str, actor: Optional[User] = None, **detail) -> LeadEvent:
    event = LeadEvent(
        lead_id=lead.id,
        type=type_,
        actor_id=actor.id if actor else None,
        detail=json.dumps(detail, default=str) if detail else None,
    )
    db.add(event)
    return event


def _months_between(born: date, on: date) -> int:
    months = (on.year - born.year) * 12 + (on.month - born.month)
    if on.day < born.day:
        months -= 1
    return months


def match_age_group(db: Session, child: LeadChild) -> Optional[AgeGroup]:
    """Age group the child will be in on their desired start date (or today)."""
    born = child.birth_date or child.due_date
    if not born:
        return None
    on = max(child.desired_start_date or date.today(), born)
    age = _months_between(born, on)
    return (
        db.query(AgeGroup)
        .filter(
            AgeGroup.is_active == True,  # noqa: E712
            AgeGroup.min_age_months <= age,
            AgeGroup.max_age_months > age,
        )
        .first()
    )


def _add_children(db: Session, lead: Lead, children: Iterable) -> None:
    for c in children:
        child = LeadChild(
            lead_id=lead.id,
            first_name=c.first_name.strip(),
            last_name=(c.last_name or "").strip() or None,
            birth_date=c.birth_date,
            due_date=c.due_date if not c.birth_date else None,
            desired_start_date=c.desired_start_date,
            days_needed=",".join(c.days_needed) or None,
        )
        group = match_age_group(db, child)
        child.age_group_id = group.id if group else None
        db.add(child)


def create_lead(db: Session, data, *, source: str, actor: Optional[User] = None,
                priority_tier: str = "standard", notes: Optional[str] = None) -> Lead:
    ts = now()
    lead = Lead(
        parent_first_name=data.parent_first_name.strip(),
        parent_last_name=data.parent_last_name.strip(),
        email=(str(data.email).lower() if data.email else None),
        phone=data.phone,
        preferred_contact=data.preferred_contact,
        source=source,
        heard_about=getattr(data, "heard_about", None),
        message=getattr(data, "message", None),
        notes=notes,
        stage="inquiry",
        stage_changed_at=ts,
        priority_tier=priority_tier,
        status_token=secrets.token_urlsafe(32),
    )
    db.add(lead)
    db.flush()
    _add_children(db, lead, data.children)
    log_event(db, lead, "created", actor, source=source)
    db.commit()
    db.refresh(lead)
    return lead


def _first_child_name(lead: Lead) -> str:
    return lead.children[0].first_name if lead.children else ""


def _email_context(lead: Lead) -> dict:
    return {
        "parent_first_name": lead.parent_first_name,
        "child_first_name": _first_child_name(lead),
        "status_link": status_link(lead),
    }


def send_lead_email(db: Session, lead: Lead, key: str, extra: Optional[dict] = None) -> Optional[str]:
    """Send a template to the lead if they have an email. Logs it on the timeline."""
    if not lead.email:
        return None
    result = email_service.send_email(db, lead.email, key, {**_email_context(lead), **(extra or {})})
    if result.status != "skipped":
        log_event(db, lead, "email", template=key, status=result.status)
        db.commit()
    return result.status


def change_stage(db: Session, lead: Lead, stage: str, actor: User, lost_reason: Optional[str] = None) -> Lead:
    if stage in LOCKED_STAGES:
        raise PipelineError(f"Families move to {STAGE_LABELS[stage]} through an offer, not by hand")
    if lead.stage == "enrolled":
        raise PipelineError("This family is already enrolled")
    if lead.stage == "offered":
        raise PipelineError("This family has an open offer; withdraw it first")
    if stage == lead.stage:
        return lead

    previous = lead.stage
    lead.stage = stage
    lead.stage_changed_at = now()
    if stage == "lost":
        lead.lost_reason = lost_reason.strip()
    else:
        lead.lost_reason = None
    joined_waitlist = stage == "waitlisted" and lead.waitlist_added_at is None
    if joined_waitlist:
        lead.waitlist_added_at = lead.stage_changed_at
    log_event(db, lead, "stage_changed", actor, **{"from": previous, "to": stage, "reason": lead.lost_reason})
    db.commit()
    db.refresh(lead)

    if joined_waitlist:
        groups = sorted({c.age_group.name for c in lead.children if c.age_group})
        send_lead_email(db, lead, "waitlist_added", {"age_group": ", ".join(groups) or "requested"})
    return lead


def update_priority(db: Session, lead: Lead, tier: str, actor: User, reason: Optional[str]) -> None:
    if tier == lead.priority_tier:
        return
    log_event(db, lead, "priority_changed", actor, **{"from": lead.priority_tier, "to": tier, "reason": reason})
    lead.priority_tier = tier


def schedule_tour(db: Session, lead: Lead, tour_at: datetime, actor: User) -> Lead:
    if lead.stage in ("enrolled", "lost"):
        raise PipelineError(f"Can't book a tour for a family marked {STAGE_LABELS[lead.stage]}")
    if tour_at.tzinfo is not None:  # store naive UTC, like the rest of the app
        tour_at = (tour_at - tour_at.utcoffset()).replace(tzinfo=None)
    lead.tour_at = tour_at
    lead.tour_outcome = None
    lead.tour_reminder_sent_at = None
    log_event(db, lead, "tour_scheduled", actor, tour_at=tour_at.isoformat())
    if lead.stage == "inquiry":
        previous = lead.stage
        lead.stage, lead.stage_changed_at = "tour", now()
        log_event(db, lead, "stage_changed", actor, **{"from": previous, "to": "tour"})
    db.commit()
    db.refresh(lead)
    return lead


def record_tour_outcome(db: Session, lead: Lead, outcome: str, note: Optional[str], actor: User) -> Lead:
    if not lead.tour_at:
        raise PipelineError("No tour is booked for this family")
    lead.tour_outcome = outcome
    log_event(db, lead, "tour_outcome", actor, outcome=outcome, note=note)
    db.commit()
    db.refresh(lead)
    return lead


def format_local(dt_utc: datetime) -> str:
    """A naive-UTC time shown in the center's time zone, e.g. 'Tuesday, January 6 at 10:00 AM'."""
    try:
        tz = ZoneInfo(settings.CENTER_TIMEZONE)
    except Exception:
        tz = ZoneInfo("UTC")
    local = dt_utc.replace(tzinfo=timezone.utc).astimezone(tz)
    return f"{local:%A, %B} {local.day} at {local.strftime('%I:%M %p').lstrip('0')}"


def send_due_tour_reminders(db: Session, at: Optional[datetime] = None) -> int:
    """Email families whose tour is 12 to 36 hours away and who haven't had a reminder.
    Safe to run more than once; part of waitlist_service.run_daily."""
    at = at or now()
    due = (
        db.query(Lead)
        .filter(
            Lead.tour_at >= at + timedelta(hours=12),
            Lead.tour_at <= at + timedelta(hours=36),
            Lead.tour_reminder_sent_at.is_(None),
            Lead.tour_outcome.is_(None),
            Lead.stage.notin_(("enrolled", "lost")),
        )
        .all()
    )
    sent = 0
    for lead in due:
        status = send_lead_email(db, lead, "tour_reminder", {"tour_time": format_local(lead.tour_at)})
        if status in ("sent", "logged"):
            lead.tour_reminder_sent_at = at
            sent += 1
    db.commit()
    return sent
