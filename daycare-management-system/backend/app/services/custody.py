"""
Custody-First Access (#26)
==========================
One place that answers "what may this guardian do for this child?", used by
the parent portal, the QR kiosk and the director's custody screen.

Access levels live on ChildParent.access_level:
  full / joint  - portal access; may pick up if can_pickup
  restricted    - portal access; may NOT pick up (front desk is alerted)
  revoked       - no portal access (the child does not appear at all); may
                  NOT pick up (front desk is alerted)
"""
import json
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.child import ChildParent, Parent
from app.models.user import User

ACCESS_LEVELS = ("full", "joint", "restricted", "revoked")
PORTAL_LEVELS = ("full", "joint", "restricted")
TRACKED_FIELDS = ("access_level", "can_pickup", "has_custody", "custody_notes", "court_order_reference")
# Changing any of these signs the guardian out everywhere.
SESSION_FIELDS = ("access_level", "can_pickup", "has_custody")


def portal_allowed(link: ChildParent) -> bool:
    return (link.access_level or "full") in PORTAL_LEVELS


def pickup_allowed(link: ChildParent) -> bool:
    return (link.access_level or "full") in ("full", "joint") and bool(link.can_pickup)


def pickup_alert(link: ChildParent) -> str | None:
    """Front-desk message when this guardian must not take the child."""
    level = link.access_level or "full"
    if level == "revoked":
        return "DO NOT RELEASE. This guardian's access has been revoked. Contact the director."
    if level == "restricted":
        return "Restricted guardian: not authorized for pickup. Contact the director."
    if not link.can_pickup:
        return "Not on the pickup list for this child. Check authorized pickups."
    return None


def _snapshot(link: ChildParent) -> dict:
    return {f: getattr(link, f) for f in TRACKED_FIELDS}


def change_custody(db: Session, link: ChildParent, changes: dict, actor: User, reason: str) -> AuditLog | None:
    """
    Apply director changes to a guardian link, write one audit row and, when
    access or pickup changed, revoke all of that guardian's sessions.
    Returns the audit row, or None when nothing changed.
    """
    before = _snapshot(link)
    for field, value in changes.items():
        if field in TRACKED_FIELDS:
            setattr(link, field, value)
    after = _snapshot(link)
    diff = {f: (before[f], after[f]) for f in TRACKED_FIELDS if before[f] != after[f]}
    if not diff:
        return None

    entry = AuditLog(
        actor_id=actor.id,
        action="custody_change",
        entity_type="child_parent",
        entity_id=link.id,
        child_id=link.child_id,
        old_value=json.dumps({f: v[0] for f, v in diff.items()}),
        new_value=json.dumps({f: v[1] for f, v in diff.items()}),
        reason=reason,
    )
    db.add(entry)

    if any(f in diff for f in SESSION_FIELDS):
        parent = db.query(Parent).filter(Parent.id == link.parent_id).first()
        if parent and parent.user_id:
            user = db.query(User).filter(User.id == parent.user_id).first()
            if user:
                user.sessions_valid_after = datetime.utcnow()
    db.commit()
    db.refresh(entry)
    return entry
