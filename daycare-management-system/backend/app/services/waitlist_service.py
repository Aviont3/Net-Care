"""Ranked waitlist, spot offers and the daily upkeep job (issue #43, PR 3).

Rules, in one place so staff screens, the parent status page and the daily
job agree:

  - Rank inside an age group: priority tier (sibling, staff, standard),
    then the date the family joined the waitlist.
  - Open spots = licensed capacity - children enrolled on the start date
    - offers that hold a spot (open or accepted).
  - One open offer per family. An offer moves the family to "offered".
  - Accept keeps the spot held until PR 4 enrolls the child.
  - Decline: the family leaves, or stays on the waitlist at the back of
    the line. A missed deadline (expiry) also goes to the back of the line.
  - A director withdrawing an offer puts the family back in its old place.
  - Offering out of order needs a reason, logged on the family's timeline.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.child import Child
from app.models.enrollment_crm import (
    HOLDING_OFFER_STATUSES,
    AgeGroup,
    Lead,
    LeadChild,
    WaitlistOffer,
)
from app.models.user import User
from app.services import lead_service
from app.services.lead_service import PipelineError, log_event, now

TIER_RANK = {"sibling": 0, "staff": 1, "standard": 2}
CHECKIN_EVERY_DAYS = 30
EXPIRING_REMINDER_HOURS = 24
MAX_RESPOND_DAYS = 14


def months_between(born: date, on: date) -> int:
    months = (on.year - born.year) * 12 + (on.month - born.month)
    if on.day < born.day:
        months -= 1
    return months


# ── Capacity ──────────────────────────────────────────────────

@dataclass
class GroupCapacity:
    group: AgeGroup
    enrolled: int
    held: int

    @property
    def open_spots(self) -> int:
        return max(self.group.licensed_capacity - self.enrolled - self.held, 0)


def capacity(db: Session, on: Optional[date] = None) -> List[GroupCapacity]:
    """Capacity per active age group on a date (children counted by their age that day)."""
    on = on or date.today()
    groups = (
        db.query(AgeGroup)
        .filter(AgeGroup.is_active == True)  # noqa: E712
        .order_by(AgeGroup.sort_order, AgeGroup.min_age_months)
        .all()
    )
    dobs = [
        dob for (dob,) in db.query(Child.date_of_birth).filter(
            Child.is_active == True,  # noqa: E712
            Child.enrollment_date <= on,
            or_(Child.withdrawal_date.is_(None), Child.withdrawal_date > on),
        ).all()
    ]
    ages = [months_between(d, on) for d in dobs]
    held: Dict = {}
    for (group_id,) in db.query(WaitlistOffer.age_group_id).filter(
        WaitlistOffer.status.in_(HOLDING_OFFER_STATUSES)
    ).all():
        held[group_id] = held.get(group_id, 0) + 1
    return [
        GroupCapacity(
            group=g,
            enrolled=sum(1 for a in ages if g.min_age_months <= a < g.max_age_months),
            held=held.get(g.id, 0),
        )
        for g in groups
    ]


def open_spots(db: Session, group_id, on: date) -> int:
    for row in capacity(db, on):
        if row.group.id == group_id:
            return row.open_spots
    return 0


# ── Ranking ───────────────────────────────────────────────────

@dataclass
class WaitlistEntry:
    lead: Lead
    child: LeadChild
    position: int = 0


@dataclass
class GroupWaitlist:
    group: Optional[AgeGroup]
    entries: List[WaitlistEntry] = field(default_factory=list)


def _rank_key(lead: Lead):
    return (TIER_RANK.get(lead.priority_tier, 9), lead.waitlist_added_at or lead.created_at, lead.created_at)


def ranked_waitlist(db: Session) -> Dict[Optional[object], GroupWaitlist]:
    """Waitlisted children by age group id (None = no matching group), best first."""
    leads = (
        db.query(Lead)
        .options(selectinload(Lead.children).selectinload(LeadChild.age_group))
        .filter(Lead.stage == "waitlisted")
        .all()
    )
    by_group: Dict[Optional[object], GroupWaitlist] = {}
    for lead in sorted(leads, key=_rank_key):
        for child in lead.children:
            if child.converted_child_id:
                continue
            bucket = by_group.setdefault(child.age_group_id, GroupWaitlist(group=child.age_group))
            bucket.entries.append(WaitlistEntry(lead=lead, child=child, position=len(bucket.entries) + 1))
    return by_group


def position_in(ranked: Dict[Optional[object], GroupWaitlist], child: LeadChild) -> Optional[tuple]:
    """(position, total) of a waitlisted child in an already ranked waitlist."""
    bucket = ranked.get(child.age_group_id)
    if not bucket:
        return None
    for entry in bucket.entries:
        if entry.child.id == child.id:
            return entry.position, len(bucket.entries)
    return None


def position_of(db: Session, child: LeadChild) -> Optional[tuple]:
    """(position, total) of a waitlisted child in their age group, or None."""
    return position_in(ranked_waitlist(db), child)


# ── Offers ────────────────────────────────────────────────────

def _center_tz() -> ZoneInfo:
    try:
        return ZoneInfo(settings.CENTER_TIMEZONE)
    except Exception:
        return ZoneInfo("UTC")


def offer_deadline(respond_days: int, at: Optional[datetime] = None) -> datetime:
    """11:59 PM center time, `respond_days` days from today, as naive UTC."""
    tz = _center_tz()
    local_today = (at or now()).replace(tzinfo=timezone.utc).astimezone(tz).date()
    local_end = datetime.combine(local_today + timedelta(days=respond_days), time(23, 59), tzinfo=tz)
    return local_end.astimezone(timezone.utc).replace(tzinfo=None)


def open_offer_for(lead: Lead) -> Optional[WaitlistOffer]:
    return next((o for o in lead.offers if o.status == "open"), None)


def holding_offer_for(lead: Lead) -> Optional[WaitlistOffer]:
    return next((o for o in lead.offers if o.status in HOLDING_OFFER_STATUSES), None)


def _offer_email(db: Session, offer: WaitlistOffer, key: str) -> None:
    lead_service.send_lead_email(db, offer.lead, key, {
        "child_first_name": offer.child.first_name,
        "age_group": offer.age_group.name,
        "offer_expires": lead_service.format_local(offer.expires_at),
    })


def make_offer(db: Session, lead: Lead, *, child_id, start_date: date, respond_days: int,
               actor: User, note: Optional[str] = None, skip_reason: Optional[str] = None) -> WaitlistOffer:
    if lead.stage != "waitlisted":
        raise PipelineError("Only families on the waitlist can be offered a spot")
    if holding_offer_for(lead):
        raise PipelineError("This family already has an offer")
    child = next((c for c in lead.children if c.id == child_id), None)
    if not child:
        raise PipelineError("That child isn't on this family")
    if child.converted_child_id:
        raise PipelineError(f"{child.first_name} is already enrolled")
    if not child.age_group_id:
        raise PipelineError(f"Set an age group for {child.first_name} first")
    if start_date < date.today():
        raise PipelineError("Start date can't be in the past")
    if not 1 <= respond_days <= MAX_RESPOND_DAYS:
        raise PipelineError(f"Give the family 1 to {MAX_RESPOND_DAYS} days to answer")
    group = child.age_group
    if open_spots(db, group.id, start_date) < 1:
        raise PipelineError(
            f"No open spot in {group.name} on {start_date:%b} {start_date.day}. "
            "Pick a later start date or raise the group's capacity."
        )

    ahead = []
    bucket = ranked_waitlist(db).get(group.id)
    for entry in (bucket.entries if bucket else []):
        if entry.child.id == child.id:
            break
        if entry.lead.id != lead.id:
            ahead.append(entry)
    if ahead and not (skip_reason or "").strip():
        raise PipelineError(
            f"{len(ahead)} {'family is' if len(ahead) == 1 else 'families are'} ahead of "
            f"{child.first_name} in {group.name}. Give a reason to offer out of order."
        )

    offer = WaitlistOffer(
        lead_id=lead.id, lead_child_id=child.id, age_group_id=group.id, start_date=start_date,
        expires_at=offer_deadline(respond_days), status="open", note=(note or "").strip() or None,
        made_by=actor.id,
    )
    db.add(offer)
    lead.stage, lead.stage_changed_at = "offered", now()
    db.flush()
    if ahead:
        log_event(db, lead, "offer_out_of_order", actor, reason=skip_reason.strip(),
                  skipped=[f"{e.lead.parent_last_name} ({e.child.first_name})" for e in ahead])
    log_event(db, lead, "offer_made", actor, child=child.first_name, age_group=group.name,
              start_date=start_date.isoformat(), expires_at=offer.expires_at.isoformat())
    log_event(db, lead, "stage_changed", actor, **{"from": "waitlisted", "to": "offered"})
    db.commit()
    db.refresh(offer)
    _offer_email(db, offer, "spot_offered")
    return offer


def _back_to_waitlist(db: Session, lead: Lead, actor: Optional[User], *, keep_place: bool, at: datetime) -> None:
    lead.stage, lead.stage_changed_at = "waitlisted", at
    if not keep_place:
        lead.waitlist_added_at = at
    log_event(db, lead, "stage_changed", actor, **{"from": "offered", "to": "waitlisted", "kept_place": keep_place})


def respond(db: Session, offer: WaitlistOffer, action: str, *, actor: Optional[User] = None,
            keep_on_waitlist: bool = True, note: Optional[str] = None) -> WaitlistOffer:
    """Accept or decline. `actor` is None when the parent answers from their status page."""
    at = now()
    if offer.status == "open" and offer.expires_at < at:
        expire(db, offer, at)
        raise PipelineError("This offer has expired")
    if offer.status != "open":
        raise PipelineError(f"This offer is already {offer.status}")
    lead = offer.lead
    offer.responded_at = at
    offer.response_note = (note or "").strip()[:255] or None
    who = "staff" if actor else "parent"
    if action == "accept":
        offer.status = "accepted"
        log_event(db, lead, "offer_accepted", actor, child=offer.child.first_name, by=who)
    elif action == "decline":
        offer.status = "declined"
        log_event(db, lead, "offer_declined", actor, child=offer.child.first_name, by=who,
                  keep_on_waitlist=keep_on_waitlist, note=offer.response_note)
        if keep_on_waitlist:
            _back_to_waitlist(db, lead, actor, keep_place=False, at=at)
        else:
            lead.stage, lead.stage_changed_at, lead.lost_reason = "lost", at, "Declined the offered spot"
            log_event(db, lead, "stage_changed", actor, **{"from": "offered", "to": "lost", "reason": lead.lost_reason})
    else:
        raise PipelineError("Unknown answer")
    db.commit()
    db.refresh(offer)
    return offer


def withdraw(db: Session, offer: WaitlistOffer, actor: User, reason: str) -> WaitlistOffer:
    """The center takes an offer back. The family keeps its place in line."""
    if offer.status not in HOLDING_OFFER_STATUSES:
        raise PipelineError(f"This offer is already {offer.status}")
    at = now()
    offer.status, offer.responded_at, offer.response_note = "withdrawn", at, reason.strip()[:255]
    log_event(db, offer.lead, "offer_withdrawn", actor, child=offer.child.first_name, reason=offer.response_note)
    _back_to_waitlist(db, offer.lead, actor, keep_place=True, at=at)
    db.commit()
    db.refresh(offer)
    return offer


def expire(db: Session, offer: WaitlistOffer, at: datetime) -> None:
    offer.status, offer.responded_at = "expired", at
    log_event(db, offer.lead, "offer_expired", None, child=offer.child.first_name)
    _back_to_waitlist(db, offer.lead, None, keep_place=False, at=at)
    db.commit()


# ── Enrollment from an accepted offer (PR 4) ──────────────────

def check_can_enroll(offer: WaitlistOffer) -> None:
    if offer.status == "open":
        raise PipelineError("The family hasn't accepted this offer yet")
    if offer.status != "accepted":
        raise PipelineError(f"This offer is {offer.status}; only accepted offers can be enrolled")


def mark_enrolled(db: Session, offer: WaitlistOffer, child: Child, actor: User) -> None:
    """Link the new Child to the offer and close the family's pipeline. Does not commit,
    so it rides in the enrollment transaction."""
    check_can_enroll(offer)
    lead = offer.lead
    at = now()
    offer.status = "enrolled"
    offer.child.converted_child_id = child.id
    previous = lead.stage
    lead.stage, lead.stage_changed_at = "enrolled", at
    log_event(db, lead, "enrolled", actor, child=child.first_name, start_date=child.enrollment_date.isoformat())
    log_event(db, lead, "stage_changed", actor, **{"from": previous, "to": "enrolled"})


def send_welcome(db: Session, offer: WaitlistOffer, child: Child) -> None:
    start = child.enrollment_date
    lead_service.send_lead_email(db, offer.lead, "welcome_enrolled", {
        "child_first_name": child.first_name,
        "start_date": f"{start:%A, %B} {start.day}",
    })


# ── Parent actions from the status page ───────────────────────

def parent_withdraw(db: Session, lead: Lead, reason: Optional[str]) -> None:
    if lead.stage in ("enrolled", "lost"):
        raise PipelineError("This family is no longer on our list")
    at = now()
    for offer in lead.offers:
        if offer.status in HOLDING_OFFER_STATUSES:
            offer.status, offer.responded_at = "declined", at
    previous = lead.stage
    reason = (reason or "").strip()[:200]
    lead.stage, lead.stage_changed_at = "lost", at
    lead.lost_reason = f"Parent withdrew: {reason}" if reason else "Parent withdrew"
    log_event(db, lead, "parent_withdrew", None, reason=reason or None)
    log_event(db, lead, "stage_changed", None, **{"from": previous, "to": "lost", "reason": lead.lost_reason})
    db.commit()


def confirm_interest(db: Session, lead: Lead) -> None:
    if lead.stage != "waitlisted":
        raise PipelineError("Only families on the waitlist can confirm")
    lead.interest_confirmed_at = now()
    log_event(db, lead, "interest_confirmed", None)
    db.commit()


# ── Daily job ─────────────────────────────────────────────────

def expire_offers(db: Session, at: datetime) -> int:
    due = db.query(WaitlistOffer).filter(WaitlistOffer.status == "open", WaitlistOffer.expires_at < at).all()
    for offer in due:
        expire(db, offer, at)
    return len(due)


def send_expiring_reminders(db: Session, at: datetime) -> int:
    """One reminder when an offer has under 24 hours left (skipped for offers under 12 hours old)."""
    due = db.query(WaitlistOffer).filter(
        WaitlistOffer.status == "open",
        WaitlistOffer.expires_at >= at,
        WaitlistOffer.expires_at <= at + timedelta(hours=EXPIRING_REMINDER_HOURS),
        WaitlistOffer.expiring_reminder_sent_at.is_(None),
        WaitlistOffer.created_at <= at - timedelta(hours=12),
    ).all()
    sent = 0
    for offer in due:
        _offer_email(db, offer, "offer_expiring")
        offer.expiring_reminder_sent_at = at
        sent += 1
    db.commit()
    return sent


def send_waitlist_checkins(db: Session, at: datetime) -> int:
    """Monthly "still interested?" email to waitlisted families who haven't heard from us in 30 days."""
    cutoff = at - timedelta(days=CHECKIN_EVERY_DAYS)
    sent = 0
    for lead in db.query(Lead).filter(Lead.stage == "waitlisted", Lead.email.isnot(None)).all():
        last = max(t for t in (lead.waitlist_added_at, lead.last_checkin_sent_at, lead.interest_confirmed_at,
                               lead.stage_changed_at) if t)
        if last > cutoff:
            continue
        if lead_service.send_lead_email(db, lead, "waitlist_checkin") in ("sent", "logged"):
            lead.last_checkin_sent_at = at
            sent += 1
    db.commit()
    return sent


def run_daily(db: Session, at: Optional[datetime] = None) -> dict:
    """Everything the enrollment CRM does on its own. Safe to run as often as you like."""
    at = at or now()
    return {
        "offers_expired": expire_offers(db, at),
        "expiring_reminders": send_expiring_reminders(db, at),
        "waitlist_checkins": send_waitlist_checkins(db, at),
        "tour_reminders": lead_service.send_due_tour_reminders(db, at),
    }
