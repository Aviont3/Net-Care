"""
Push Notifications (#38, folds in #32)
======================================
Web Push (VAPID) through the app's service worker. No native app or Firebase
project is needed; the browser vendor's push service delivers the message.

Who gets what
  Parents: check-in / check-out, incidents (only once staff mark the parent
  notified, same rule as the portal), new messages from the center, center
  alerts and closures, and daily updates (feed entries wait out
  PARENT_FEED_DELAY_MINUTES, exactly like the portal feed).
  Staff: new parent messages and absence reports.

Privacy
  - Lock screens are public. Messages and incidents say only that something
    is waiting; the details stay behind sign-in. No other child is named.
  - Custody (#26): a guardian whose link to the child is revoked gets nothing,
    and the link is checked again right before sending.
  - Nothing happens unless VAPID keys are configured, and a push failure
    never breaks the action that caused it.
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Iterable, List, Optional, Sequence
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.child import Child, ChildParent, Parent
from app.models.push import NotificationPreference, PushNotification, PushSubscription
from app.models.user import User
from app.services.custody import portal_allowed

logger = logging.getLogger(__name__)

PARENT_CATEGORIES = ("checkin", "incidents", "messages", "alerts", "daily_updates")
STAFF_CATEGORIES = ("messages", "absences")
CATEGORY_LABELS = {
    "checkin": "Drop-off and pickup",
    "incidents": "Incident reports",
    "messages": "New messages",
    "alerts": "Center alerts and closures",
    "daily_updates": "Daily updates (meals, naps, activities)",
    "absences": "Absence reports",
}

# The server only ever posts to the browser vendors' push services, never to
# an address a client made up (keeps the subscribe endpoint from being used
# to make the server call internal URLs).
ALLOWED_PUSH_HOSTS = (
    "fcm.googleapis.com",                  # Chrome, Edge (new), Android
    "android.googleapis.com",
    "updates.push.services.mozilla.com",   # Firefox
    "push.services.mozilla.com",
    "web.push.apple.com",                  # Safari / iOS home-screen apps
    "notify.windows.com",                  # Edge (legacy WNS)
)

MAX_FAILURES = 5
SENT_RETENTION_DAYS = 7
TTL_SECONDS = 12 * 60 * 60


def enabled() -> bool:
    return bool(settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY)


def categories_for(user: User) -> Sequence[str]:
    return PARENT_CATEGORIES if user.role == "parent" else STAFF_CATEGORIES


def endpoint_allowed(endpoint: str) -> bool:
    try:
        u = urlparse(endpoint)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host:
        return False
    return any(host == h or host.endswith("." + h) for h in ALLOWED_PUSH_HOSTS)


# ── Preferences ──────────────────────────────────────────────────────────

def get_preferences(db: Session, user: User) -> dict:
    row = db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id).first()
    return {c: (getattr(row, c) if row else True) for c in categories_for(user)}


def set_preferences(db: Session, user: User, changes: dict) -> dict:
    row = db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id).first()
    if row is None:
        row = NotificationPreference(user_id=user.id)
        db.add(row)
    for c in categories_for(user):
        if c in changes and changes[c] is not None:
            setattr(row, c, bool(changes[c]))
    db.commit()
    return get_preferences(db, user)


def _wants(db: Session, user_ids: Iterable[UUID], category: str) -> List[UUID]:
    ids = list(dict.fromkeys(user_ids))
    if not ids:
        return []
    off = {
        r.user_id for r in db.query(NotificationPreference).filter(NotificationPreference.user_id.in_(ids)).all()
        if not getattr(r, category, True)
    }
    with_device = {
        uid for (uid,) in db.query(PushSubscription.user_id)
        .filter(PushSubscription.user_id.in_(ids), PushSubscription.is_active == True)  # noqa: E712
        .distinct().all()
    }
    return [u for u in ids if u not in off and u in with_device]


# ── Subscriptions ────────────────────────────────────────────────────────

def save_subscription(db: Session, user: User, endpoint: str, p256dh: str, auth: str, user_agent: str = "") -> PushSubscription:
    """
    Store this device for the signed-in person. A device that was registered to
    someone else (shared tablet) moves to the new person, so the previous
    account stops getting pushes there.
    """
    sub = db.query(PushSubscription).filter(PushSubscription.endpoint == endpoint).first()
    if sub is None:
        sub = PushSubscription(endpoint=endpoint, user_id=user.id, p256dh=p256dh, auth=auth)
        db.add(sub)
    sub.user_id = user.id
    sub.p256dh = p256dh
    sub.auth = auth
    sub.user_agent = (user_agent or "")[:255]
    sub.is_active = True
    sub.failure_count = 0
    db.commit()
    db.refresh(sub)
    return sub


def remove_subscription(db: Session, user: User, endpoint: str) -> bool:
    sub = db.query(PushSubscription).filter(
        PushSubscription.endpoint == endpoint, PushSubscription.user_id == user.id
    ).first()
    if sub is None:
        return False
    db.delete(sub)
    db.commit()
    return True


def device_count(db: Session, user: User) -> int:
    return db.query(PushSubscription).filter(
        PushSubscription.user_id == user.id, PushSubscription.is_active == True  # noqa: E712
    ).count()


# ── Recipients ───────────────────────────────────────────────────────────

def guardian_user_ids(db: Session, child_id: UUID) -> List[UUID]:
    """Portal accounts of guardians allowed to see this (active) child."""
    rows = (
        db.query(ChildParent, Parent.user_id)
        .join(Parent, Parent.id == ChildParent.parent_id)
        .join(Child, Child.id == ChildParent.child_id)
        .join(User, User.id == Parent.user_id)
        .filter(ChildParent.child_id == child_id, Child.is_active == True, User.is_active == True)  # noqa: E712
        .all()
    )
    return list(dict.fromkeys(uid for link, uid in rows if uid and portal_allowed(link)))


def all_guardian_user_ids(db: Session) -> List[UUID]:
    """Every portal account allowed to see at least one active child."""
    rows = (
        db.query(ChildParent, Parent.user_id)
        .join(Parent, Parent.id == ChildParent.parent_id)
        .join(Child, Child.id == ChildParent.child_id)
        .join(User, User.id == Parent.user_id)
        .filter(Child.is_active == True, User.is_active == True)  # noqa: E712
        .all()
    )
    return list(dict.fromkeys(uid for link, uid in rows if uid and portal_allowed(link)))


def staff_user_ids(db: Session) -> List[UUID]:
    return [
        uid for (uid,) in db.query(User.id)
        .filter(User.role.in_(("admin", "staff")), User.is_active == True)  # noqa: E712
        .all()
    ]


def _still_allowed(db: Session, user_id: UUID, child_id: Optional[UUID]) -> bool:
    if child_id is None:
        return True
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return False
    if user.role != "parent":
        return True
    return user_id in guardian_user_ids(db, child_id)


# ── Queue ────────────────────────────────────────────────────────────────

def queue(
    db: Session,
    user_ids: Iterable[UUID],
    category: str,
    title: str,
    body: str = "",
    url: str = "/",
    *,
    tag: Optional[str] = None,
    child_id: Optional[UUID] = None,
    source_type: Optional[str] = None,
    source_id: Optional[UUID] = None,
    delay_minutes: int = 0,
    send_after: Optional[datetime] = None,
    collapse_pending: bool = False,
) -> int:
    """
    Queue one push per person who wants this category and has a device.
    collapse_pending: skip people who already have an unsent push with the
    same tag (a burst of feed entries becomes one notification).
    Never raises; returns how many were queued.
    """
    if not enabled():
        return 0
    try:
        recipients = _wants(db, user_ids, category)
        if collapse_pending and tag and recipients:
            waiting = {
                uid for (uid,) in db.query(PushNotification.user_id).filter(
                    PushNotification.user_id.in_(recipients),
                    PushNotification.tag == tag,
                    PushNotification.status == "pending",
                ).all()
            }
            recipients = [u for u in recipients if u not in waiting]
        send_after = max(send_after or datetime.utcnow(), datetime.utcnow() + timedelta(minutes=max(0, delay_minutes)))
        for uid in recipients:
            db.add(PushNotification(
                user_id=uid, category=category, title=title[:120], body=(body or "")[:255], url=url[:255],
                tag=tag, child_id=child_id, source_type=source_type, source_id=source_id,
                send_after=send_after, status="pending",
            ))
        db.commit()
        return len(recipients)
    except Exception:
        logger.exception("Could not queue push notifications")
        db.rollback()
        return 0


# ── Event helpers (called by the endpoints after their own commit) ───────

def _center() -> str:
    return settings.DAYCARE_NAME or "the center"


def _fmt_time(t) -> str:
    if t is None:
        return ""
    s = t.strftime("%I:%M %p")
    return s[1:] if s.startswith("0") else s


def child_checked_in(db: Session, child: Child, at) -> int:
    return queue(db, guardian_user_ids(db, child.id), "checkin",
                 f"{child.first_name} was checked in", f"Dropped off at {_fmt_time(at)}.", "/parent",
                 tag=f"attendance-{child.id}", child_id=child.id)


def child_checked_out(db: Session, child: Child, at, by: Optional[str] = None) -> int:
    """`by` is set when someone other than a guardian took the child, so parents learn who."""
    title = f"{child.first_name} was checked out"
    body = "Open the app to see pickup details." if by else f"Picked up at {_fmt_time(at)}."
    return queue(db, guardian_user_ids(db, child.id), "checkin",
                 title, body, "/parent",
                 tag=f"attendance-{child.id}", child_id=child.id)


def pickup_request(db: Session, child: Child, user_ids: Iterable[UUID], pass_id: UUID) -> int:
    """Someone is at the door and needs a parent's signature. The name stays off the lock screen."""
    return queue(db, user_ids, "checkin", f"Someone is here to pick up {child.first_name}",
                 "Open the app to approve or decline.", "/parent",
                 tag=f"pickup-{pass_id}", child_id=child.id, source_type="pickup_pass", source_id=pass_id)


def incident_shared(db: Session, child: Child, incident_id: UUID) -> int:
    return queue(db, guardian_user_ids(db, child.id), "incidents",
                 f"Incident report for {child.first_name}",
                 "The center shared an incident report. Open the app to read it.", "/parent",
                 tag=f"incident-{incident_id}", child_id=child.id, source_type="incident", source_id=incident_id)


def message_to_parent(db: Session, parent: Parent, thread_id: UUID, child_id: Optional[UUID]) -> int:
    if not parent.user_id:
        return 0
    if child_id is not None and parent.user_id not in guardian_user_ids(db, child_id):
        return 0
    return queue(db, [parent.user_id], "messages", f"New message from {_center()}",
                 "Open the app to read it.", "/parent?tab=messages",
                 tag=f"thread-{thread_id}", child_id=child_id)


def message_to_staff(db: Session, parent_name: str, thread_id: UUID) -> int:
    return queue(db, staff_user_ids(db), "messages", f"New message from {parent_name}",
                 "Open Messages to reply.", "/messages", tag=f"thread-{thread_id}")


def absence_to_staff(db: Session, child: Child, dates: str, reason: str) -> int:
    return queue(db, staff_user_ids(db), "absences", f"{child.first_name} will be out",
                 f"{dates} ({reason}).", "/calendar", tag=f"absence-{child.id}")


def _morning_of(day) -> Optional[datetime]:
    """7 AM center time on a future day, as naive UTC; None for today or the past."""
    from datetime import date as date_cls, time as time_cls, timezone
    from zoneinfo import ZoneInfo

    if day is None or day <= date_cls.today():
        return None
    try:
        tz = ZoneInfo(settings.CENTER_TIMEZONE)
    except Exception:
        tz = timezone.utc
    local = datetime.combine(day, time_cls(7, 0), tzinfo=tz)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def center_alert(db: Session, announcement) -> int:
    body = (announcement.content or "").strip().replace("\n", " ")
    if len(body) > 140:
        body = body[:137].rstrip() + "..."
    return queue(db, all_guardian_user_ids(db), "alerts", announcement.title, body, "/parent",
                 tag=f"alert-{announcement.id}", source_type="announcement", source_id=announcement.id,
                 send_after=_morning_of(announcement.announcement_date))


ACTIVITY_WORDS = {"meal": "meal", "nap": "nap", "diaper": "diaper change", "play": "playtime",
                  "learning": "learning activity", "outdoor": "outdoor time"}


def feed_entry(db: Session, activity) -> int:
    """New feed entry: sent once the parent feed delay has passed, and only if it still exists."""
    child = db.get(Child, activity.child_id)
    if child is None:
        return 0
    word = activity.meal_type if activity.activity_type == "meal" and activity.meal_type else ACTIVITY_WORDS.get(activity.activity_type, "update")
    return queue(db, guardian_user_ids(db, child.id), "daily_updates",
                 f"New update for {child.first_name}", f"A {word} was added to today's feed.", "/parent",
                 tag=f"feed-{child.id}", child_id=child.id, source_type="activity", source_id=activity.id,
                 delay_minutes=settings.PARENT_FEED_DELAY_MINUTES, collapse_pending=True)


def daily_report_ready(db: Session, child: Child, report_id: UUID) -> int:
    return queue(db, guardian_user_ids(db, child.id), "daily_updates",
                 f"{child.first_name}'s daily report is ready", "See how the day went.", "/parent",
                 tag=f"report-{child.id}", child_id=child.id, source_type="daily_report", source_id=report_id,
                 collapse_pending=True)


# ── Delivery ─────────────────────────────────────────────────────────────

class PushGone(Exception):
    """The push service says this subscription no longer exists (404/410)."""


def _send(sub: PushSubscription, payload: dict) -> None:
    """Send one encrypted push. Raises PushGone or another exception on failure."""
    from pywebpush import WebPushException, webpush

    try:
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload),
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": settings.VAPID_SUBJECT},
            ttl=TTL_SECONDS,
            timeout=10,
        )
    except WebPushException as e:
        code = getattr(getattr(e, "response", None), "status_code", None)
        if code in (404, 410):
            raise PushGone() from e
        raise


def _source_still_valid(db: Session, n: PushNotification) -> bool:
    if n.source_type == "activity":
        from app.models.daily_operations import Activity
        return db.get(Activity, n.source_id) is not None
    if n.source_type == "incident":
        from app.models.health_safety import IncidentReport
        r = db.get(IncidentReport, n.source_id)
        return r is not None and bool(r.parent_notified)
    if n.source_type == "pickup_pass":
        from app.models.pickup import PickupPass
        p = db.get(PickupPass, n.source_id)
        return p is not None and p.status == "requested"
    if n.source_type == "announcement":
        from app.models.communication import Announcement
        a = db.get(Announcement, n.source_id)
        return a is not None and bool(a.is_active)
    return True


def send_to_user(db: Session, user_id: UUID, payload: dict) -> int:
    """Send now to every active device of one person. Returns devices reached."""
    reached = 0
    subs = db.query(PushSubscription).filter(
        PushSubscription.user_id == user_id, PushSubscription.is_active == True  # noqa: E712
    ).all()
    for sub in subs:
        try:
            _send(sub, payload)
            sub.failure_count = 0
            sub.last_success_at = datetime.utcnow()
            reached += 1
        except PushGone:
            db.delete(sub)
        except Exception as e:  # network trouble, bad keys...
            logger.warning("Push to a device failed: %s", e)
            sub.failure_count = (sub.failure_count or 0) + 1
            if sub.failure_count >= MAX_FAILURES:
                sub.is_active = False
    db.commit()
    return reached


# A worker that dies after claiming a row leaves it in "sending". Re-queue
# those claims so the next run can deliver them.
STALE_SENDING = timedelta(minutes=2)


def deliver_due(db: Session, now: Optional[datetime] = None, limit: int = 200) -> dict:
    """Send queued pushes whose time has come. Safe to run from several processes."""
    now = now or datetime.utcnow()
    stats = {"sent": 0, "skipped": 0, "failed": 0}
    if not enabled():
        return stats
    stale_before = now - STALE_SENDING
    db.query(PushNotification).filter(
        PushNotification.status == "sending",
        PushNotification.updated_at < stale_before,
    ).update({"status": "pending", "updated_at": now}, synchronize_session=False)
    db.commit()
    due = (
        db.query(PushNotification.id)
        .filter(PushNotification.status == "pending", PushNotification.send_after <= now)
        .order_by(PushNotification.send_after)
        .limit(limit)
        .all()
    )
    for (nid,) in due:
        # Claim the row so a second API instance doesn't send it too.
        claimed = (
            db.query(PushNotification)
            .filter(PushNotification.id == nid, PushNotification.status == "pending")
            .update({"status": "sending", "updated_at": now}, synchronize_session=False)
        )
        db.commit()
        if not claimed:
            continue
        try:
            n = db.get(PushNotification, nid)
            n.attempts = (n.attempts or 0) + 1
            if not _still_allowed(db, n.user_id, n.child_id) or not _source_still_valid(db, n):
                n.status = "skipped"
                stats["skipped"] += 1
                db.commit()
                continue
            pref_ok = n.user_id in _wants(db, [n.user_id], n.category)
            if not pref_ok:
                n.status = "skipped"
                stats["skipped"] += 1
                db.commit()
                continue
            payload = {"title": n.title, "body": n.body, "url": n.url, "tag": n.tag or n.category}
            reached = send_to_user(db, n.user_id, payload)
            n = db.get(PushNotification, nid)
            n.status = "sent" if reached else "failed"
            n.sent_at = datetime.utcnow()
            stats["sent" if reached else "failed"] += 1
            db.commit()
        except Exception:
            logger.exception("Push delivery failed for %s", nid)
            db.rollback()
            n = db.get(PushNotification, nid)
            if n is not None and n.status == "sending":
                n.status = "failed"
                db.commit()
            stats["failed"] += 1

    # Housekeeping: queued text names a child, so don't keep it around.
    cutoff = now - timedelta(days=SENT_RETENTION_DAYS)
    db.query(PushNotification).filter(
        PushNotification.status != "pending", PushNotification.updated_at < cutoff
    ).delete(synchronize_session=False)
    db.commit()
    return stats
