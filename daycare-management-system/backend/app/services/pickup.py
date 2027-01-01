"""
Pickup by someone other than a parent
=====================================
A child leaves with a guardian who may pick up, or with someone a guardian
signed for. This is the one place that decides it; the kiosk, the attendance
API and the parent portal all come through here.

Illinois licensing for day care homes (89 Ill. Adm. Code 406.12) asks for the
parents' written designation, photo ID from anyone the caregiver does not
know, and a record of who took the child, when, and how they left.
"""
import json
import secrets
import uuid
from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import verify_password
from app.core.throttle import password_throttle
from app.models.audit import AuditLog
from app.models.child import Child, ChildParent, Parent
from app.models.daily_operations import Attendance
from app.models.pickup import PickupPass
from app.models.user import User
from app.services.custody import blocked_guardian_alert, pickup_allowed, same_name

ID_CHECKS = ("photo_id", "known")
LEFT_BY = ("car", "foot", "taxi", "other")
MAX_PASS_DAYS = 90

NEEDS_SIGNATURE = (
    "A parent has not signed for this person to pick up. Use the kiosk to ask the parent to sign, "
    "or enter the full name of a parent or guardian."
)


def may_sign(link: Optional[ChildParent]) -> bool:
    """A guardian can hand on only the pickup right they hold themselves."""
    return link is not None and pickup_allowed(link) and bool(link.has_custody)


def link_between(db: Session, parent_ids: List[UUID], child_id: UUID) -> Optional[ChildParent]:
    """The link that lets one of these guardian records sign for the child, if any."""
    if not parent_ids:
        return None
    links = db.query(ChildParent).filter(
        ChildParent.parent_id.in_(parent_ids), ChildParent.child_id == child_id
    ).all()
    return next((link for link in links if may_sign(link)), None)


def pickup_guardians(db: Session, child_id: UUID) -> List[Parent]:
    rows = (
        db.query(ChildParent, Parent)
        .join(Parent, Parent.id == ChildParent.parent_id)
        .filter(ChildParent.child_id == child_id)
        .order_by(ChildParent.is_primary.desc(), Parent.first_name)
        .all()
    )
    return [parent for link, parent in rows if pickup_allowed(link)]


def signing_guardians(db: Session, child_id: UUID) -> List[Parent]:
    """Guardians who may sign and have an active portal account to sign with."""
    rows = (
        db.query(ChildParent, Parent)
        .join(Parent, Parent.id == ChildParent.parent_id)
        .join(User, User.id == Parent.user_id)
        .filter(ChildParent.child_id == child_id, User.is_active == True)  # noqa: E712
        .all()
    )
    return [parent for link, parent in rows if may_sign(link)]


def new_code(db: Session) -> str:
    while True:
        code = f"{secrets.randbelow(1_000_000):06d}"
        taken = db.query(PickupPass.id).filter(
            PickupPass.pickup_code == code, PickupPass.end_date >= date.today()
        ).first()
        if not taken:
            return code


def is_usable(db: Session, p: PickupPass, today: Optional[date] = None) -> bool:
    """Signed, in date, and both people are still in good standing (#26)."""
    today = today or date.today()
    if p.status != "approved" or not (p.start_date <= today <= p.end_date):
        return False
    if link_between(db, [p.signed_by_parent_id], p.child_id) is None:
        return False
    return blocked_guardian_alert(db, p.child_id, p.person_name) is None


def usable_passes(db: Session, *criteria) -> List[PickupPass]:
    today = date.today()
    rows = db.query(PickupPass).filter(
        PickupPass.status == "approved", PickupPass.start_date <= today, PickupPass.end_date >= today, *criteria
    ).order_by(PickupPass.created_at).all()
    return [p for p in rows if is_usable(db, p, today)]


def audit(db: Session, actor: User, action: str, p: PickupPass, reason: str) -> None:
    db.add(AuditLog(
        actor_id=actor.id, action=action, entity_type="pickup_pass", entity_id=p.id, child_id=p.child_id,
        new_value=json.dumps({"person": p.person_name, "from": str(p.start_date), "to": str(p.end_date)}),
        reason=reason,
    ))


def new_batch_id() -> UUID:
    return uuid.uuid4()


def sign(db: Session, p: PickupPass, user: User, parent_id: UUID, name: str, strokes: Optional[list], code: str) -> None:
    p.status = "approved"
    p.pickup_code = code
    p.signed_by_user_id = user.id
    p.signed_by_parent_id = parent_id
    p.signed_name = name
    p.signature_strokes = strokes
    p.signed_at = datetime.utcnow()
    audit(db, user, "pickup_signed", p, "Parent signed for someone else to pick up")


def authorize_release(
    db: Session, attendance: Attendance, *, name: str, pass_id: Optional[UUID], id_check: Optional[str],
    left_by: Optional[str], override_reason: Optional[str], override_password: Optional[str],
    user: User, ip: str, guardian_id: Optional[UUID] = None,
) -> str:
    """
    Decide whether the child may leave with this person and note the grounds on
    the attendance row. Returns the name to record; raises when they may not.
    """
    child_id = attendance.child_id
    if guardian_id is not None and pass_id is None:
        guardian = next((g for g in pickup_guardians(db, child_id) if g.id == guardian_id), None)
        if guardian is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=NEEDS_SIGNATURE)
        name = f"{guardian.first_name} {guardian.last_name}"
    alert = blocked_guardian_alert(db, child_id, name)
    if alert:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=alert)

    if pass_id is None:
        if guardian_id is not None:
            return name
        if not settings.REQUIRE_PICKUP_SIGNATURE:
            return name
        if any(same_name(f"{g.first_name} {g.last_name}", name) for g in pickup_guardians(db, child_id)):
            return name
        if override_reason:
            return _release_on_paper(db, attendance, name, id_check, left_by, override_reason, override_password, user, ip)

    criteria = [PickupPass.child_id == child_id]
    if pass_id is not None:
        criteria.append(PickupPass.id == pass_id)
    p = next((x for x in usable_passes(db, *criteria) if pass_id is not None or same_name(x.person_name, name)), None)
    if p is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=NEEDS_SIGNATURE)
    _require_checks(id_check, left_by)
    attendance.pickup_pass_id = p.id
    attendance.pickup_id_check = id_check
    attendance.pickup_left_by = left_by
    return p.person_name


def _require_checks(id_check: Optional[str], left_by: Optional[str]) -> None:
    if id_check not in ID_CHECKS or left_by not in LEFT_BY:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Check this person's photo ID and record how they are leaving. The kiosk asks for both.",
        )


def _release_on_paper(db, attendance, name, id_check, left_by, reason, password, user, ip) -> str:
    """The parent can't use the app and gave written permission another way. Staff vouch with their password."""
    if len(reason.strip()) < 5:
        raise HTTPException(status_code=422, detail="Say how the parent gave written permission.")
    _require_checks(id_check, left_by)
    password_throttle.check(user.email, ip)
    if not password or not verify_password(password, user.password_hash):
        password_throttle.failed(user.email, ip)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="That password is not right.")
    password_throttle.succeeded(user.email, ip)
    attendance.pickup_id_check = id_check
    attendance.pickup_left_by = left_by
    attendance.pickup_override_reason = reason.strip()
    db.add(AuditLog(
        actor_id=user.id, action="pickup_override", entity_type="attendance", entity_id=attendance.id,
        child_id=attendance.child_id, new_value=json.dumps({"person": name}), reason=reason.strip(),
    ))
    return name


def child_names(db: Session, ids) -> dict:
    return {c.id: c for c in db.query(Child).filter(Child.id.in_(list(ids))).all()}
