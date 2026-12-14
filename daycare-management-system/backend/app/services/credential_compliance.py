"""
Staff Credential Compliance Service
====================================
Keeps staff credentials (background checks, CPR, First Aid, ...) honest over
time and turns upcoming expirations into compliance alerts.

Three jobs:
  1. refresh_expired_flags  - is_expired was only set when a credential was
     created or edited, so it went stale the day a credential lapsed. This
     recomputes it from expiration_date.
  2. staff_clearance        - one row per active staff member saying whether
     they are cleared to work, and which required credentials are missing,
     expired or expiring.
  3. generate_credential_alerts - creates or updates ComplianceAlert rows at
     90/60/30 days before expiry and on expiry, and auto-resolves alerts once
     a credential is renewed (a newer credential of the same type exists).

Only the newest credential per (staff member, credential type) counts, so
uploading a renewed background check clears the old one's alerts.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.compliance import StaffCredential
from app.models.compliance_monitoring import ComplianceAlert
from app.models.user import User

# Credentials every working staff member must hold. Background checks are the
# one that blocks clearance outright; the list is easy to change per state.
REQUIRED_CREDENTIALS: Tuple[str, ...] = ("Background Check", "CPR", "First Aid")

# Days-before-expiry warning windows, widest first.
WARNING_WINDOWS: Tuple[int, ...] = (90, 60, 30)

WINDOW_SEVERITY: Dict[int, str] = {90: "low", 60: "medium", 30: "high"}

STAFF_ROLES: Tuple[str, ...] = ("admin", "staff")

ALERT_EXPIRING = "expiring_credential"
ALERT_EXPIRED = "expired_credential"
ALERT_MISSING = "missing_credential"
CREDENTIAL_ALERT_TYPES = (ALERT_EXPIRING, ALERT_EXPIRED, ALERT_MISSING)


@dataclass
class CredentialState:
    credential: StaffCredential
    status: str  # "current" | "expiring" | "expired"
    days_until_expiration: Optional[int]
    window: Optional[int]  # 90/60/30 when expiring, else None


def warning_window(days_until_expiration: int) -> Optional[int]:
    """Smallest warning window the credential has entered, or None."""
    entered = [w for w in WARNING_WINDOWS if days_until_expiration <= w]
    return min(entered) if entered else None


def credential_state(credential: StaffCredential, today: date) -> CredentialState:
    exp = credential.expiration_date
    if exp is None:
        return CredentialState(credential, "current", None, None)
    days = (exp - today).days
    if days < 0:
        return CredentialState(credential, "expired", days, None)
    window = warning_window(days)
    return CredentialState(credential, "expiring" if window else "current", days, window)


def _sort_key(credential: StaffCredential):
    # Newest = latest expiration; a credential with no expiration outranks any
    # dated one. Ties fall back to issue date then creation time.
    exp = credential.expiration_date or date.max
    created = credential.created_at or datetime.min
    return (exp, credential.issue_date or date.min, created)


def latest_credentials(credentials: Iterable[StaffCredential]) -> Dict[Tuple, StaffCredential]:
    """Newest credential per (user_id, credential_type)."""
    latest: Dict[Tuple, StaffCredential] = {}
    for cred in credentials:
        key = (cred.user_id, cred.credential_type)
        if key not in latest or _sort_key(cred) > _sort_key(latest[key]):
            latest[key] = cred
    return latest


def refresh_expired_flags(db: Session, today: Optional[date] = None) -> int:
    """Recompute StaffCredential.is_expired from expiration_date. Returns rows changed."""
    today = today or date.today()
    changed = 0
    for cred in db.query(StaffCredential).all():
        should_be = cred.expiration_date is not None and cred.expiration_date < today
        if cred.is_expired != should_be:
            cred.is_expired = should_be
            changed += 1
    if changed:
        db.commit()
    return changed


def _active_staff(db: Session) -> List[User]:
    return (
        db.query(User)
        .filter(User.role.in_(STAFF_ROLES), User.is_active == True)  # noqa: E712
        .order_by(User.last_name, User.first_name)
        .all()
    )


def staff_clearance(db: Session, today: Optional[date] = None) -> List[dict]:
    """
    One summary per active staff member.

    clearance:
      - "not_cleared": background check missing or expired
      - "action_needed": another required credential is missing or expired
      - "expiring": everything required is current, but something is inside
        a warning window
      - "cleared": all required credentials current and outside 90 days
    """
    today = today or date.today()
    staff = _active_staff(db)
    staff_ids = [u.id for u in staff]
    creds = (
        db.query(StaffCredential).filter(StaffCredential.user_id.in_(staff_ids)).all()
        if staff_ids else []
    )
    latest = latest_credentials(creds)

    results = []
    for user in staff:
        held = {ctype: c for (uid, ctype), c in latest.items() if uid == user.id}
        states = {ctype: credential_state(c, today) for ctype, c in held.items()}

        missing = [t for t in REQUIRED_CREDENTIALS if t not in held]
        expired = sorted(t for t, s in states.items() if s.status == "expired")
        expiring = sorted(
            (
                {
                    "credential_id": str(s.credential.id),
                    "credential_type": t,
                    "expiration_date": s.credential.expiration_date.isoformat(),
                    "days_until_expiration": s.days_until_expiration,
                    "window": s.window,
                }
                for t, s in states.items()
                if s.status == "expiring"
            ),
            key=lambda e: e["days_until_expiration"],
        )

        bg_ok = "Background Check" in held and states["Background Check"].status != "expired"
        required_problem = any(t in missing or t in expired for t in REQUIRED_CREDENTIALS)
        if not bg_ok:
            clearance = "not_cleared"
        elif required_problem:
            clearance = "action_needed"
        elif expiring:
            clearance = "expiring"
        else:
            clearance = "cleared"

        next_exp = min(
            (s.credential.expiration_date for s in states.values()
             if s.credential.expiration_date and s.status != "expired"),
            default=None,
        )

        results.append({
            "user_id": str(user.id),
            "user_name": f"{user.first_name} {user.last_name}",
            "role": user.role,
            "clearance": clearance,
            "missing_required": missing,
            "expired": expired,
            "expiring": expiring,
            "next_expiration_date": next_exp.isoformat() if next_exp else None,
        })
    return results


def _open_alert_index(db: Session) -> Dict[Tuple[str, str, str], ComplianceAlert]:
    """Open credential alerts keyed by (alert_type, entity_id, description-key)."""
    index = {}
    open_alerts = (
        db.query(ComplianceAlert)
        .filter(
            ComplianceAlert.alert_type.in_(CREDENTIAL_ALERT_TYPES),
            ComplianceAlert.is_resolved == False,  # noqa: E712
        )
        .all()
    )
    for alert in open_alerts:
        index[_alert_key(alert.alert_type, alert.entity_id, alert.description)] = alert
    return index


def _alert_key(alert_type: str, entity_id, description: str) -> Tuple[str, str, str]:
    # Missing-credential alerts are per (staff, type), and the type lives in
    # the description; every other alert is unique per credential id.
    if alert_type == ALERT_MISSING:
        return (alert_type, str(entity_id), description.split(" is missing ")[-1])
    return (alert_type, str(entity_id), "")


def generate_credential_alerts(db: Session, today: Optional[date] = None) -> dict:
    """
    Bring credential alerts in line with today's credentials.

    Safe to run repeatedly (e.g. daily): it updates existing open alerts
    instead of duplicating them, and resolves alerts that no longer apply.
    """
    today = today or date.today()
    flags_changed = refresh_expired_flags(db, today)

    staff = _active_staff(db)
    staff_by_id = {u.id: u for u in staff}
    creds = (
        db.query(StaffCredential).filter(StaffCredential.user_id.in_(list(staff_by_id))).all()
        if staff_by_id else []
    )
    latest = latest_credentials(creds)

    wanted: Dict[Tuple[str, str, str], dict] = {}

    for (user_id, ctype), cred in latest.items():
        user = staff_by_id[user_id]
        name = f"{user.first_name} {user.last_name}"
        state = credential_state(cred, today)
        if state.status == "expired":
            severity = "critical" if ctype in REQUIRED_CREDENTIALS else "high"
            desc = f"{name}'s {ctype} expired on {cred.expiration_date.isoformat()}"
            if ctype == "Background Check":
                desc += " and they are not cleared to work with children until it is renewed"
            alert_type = ALERT_EXPIRED
        elif state.status == "expiring":
            severity = WINDOW_SEVERITY[state.window]
            desc = (
                f"{name}'s {ctype} expires on {cred.expiration_date.isoformat()} "
                f"({state.days_until_expiration} days)"
            )
            alert_type = ALERT_EXPIRING
        else:
            continue
        wanted[_alert_key(alert_type, cred.id, desc)] = {
            "alert_type": alert_type,
            "entity_type": "staff_credential",
            "entity_id": cred.id,
            "description": desc,
            "due_date": cred.expiration_date,
            "severity": severity,
        }

    for user in staff:
        name = f"{user.first_name} {user.last_name}"
        for ctype in REQUIRED_CREDENTIALS:
            if (user.id, ctype) in latest:
                continue
            desc = f"{name} is missing {ctype}"
            wanted[_alert_key(ALERT_MISSING, user.id, desc)] = {
                "alert_type": ALERT_MISSING,
                "entity_type": "staff",
                "entity_id": user.id,
                "description": desc,
                "due_date": None,
                "severity": "critical" if ctype == "Background Check" else "high",
            }

    existing = _open_alert_index(db)
    created = updated = resolved = 0

    for key, fields in wanted.items():
        alert = existing.pop(key, None)
        if alert is None:
            db.add(ComplianceAlert(**fields, is_resolved=False))
            created += 1
        elif (alert.severity, alert.description, alert.due_date) != (
            fields["severity"], fields["description"], fields["due_date"]
        ):
            alert.severity = fields["severity"]
            alert.description = fields["description"]
            alert.due_date = fields["due_date"]
            updated += 1

    # Anything still open that we no longer want: renewed, deleted, or the
    # staff member left. Resolve it so the alerts list stays trustworthy.
    now = datetime.utcnow()
    for alert in existing.values():
        alert.is_resolved = True
        alert.resolved_at = now
        resolved += 1

    db.commit()
    return {
        "checked_on": today.isoformat(),
        "staff_checked": len(staff),
        "expired_flags_updated": flags_changed,
        "alerts_created": created,
        "alerts_updated": updated,
        "alerts_resolved": resolved,
        "open_credential_alerts": len(wanted),
    }


# ============================================
# CHILD IMMUNIZATIONS
# ============================================

ALERT_IMMUNIZATION_EXPIRING = "expiring_immunization"
ALERT_IMMUNIZATION_EXPIRED = "expired_immunization"
IMMUNIZATION_ALERT_TYPES = (ALERT_IMMUNIZATION_EXPIRING, ALERT_IMMUNIZATION_EXPIRED)


def _latest_immunizations(records) -> Dict[Tuple, "ImmunizationRecord"]:
    """Newest record per (child_id, vaccine name); a later dose supersedes an older one."""
    latest = {}
    for rec in records:
        key = (rec.child_id, rec.vaccine_name.strip().lower())
        rank = (rec.expiration_date or date.max, rec.administration_date or date.min)
        if key not in latest:
            latest[key] = rec
            continue
        cur = latest[key]
        if rank > (cur.expiration_date or date.max, cur.administration_date or date.min):
            latest[key] = rec
    return latest


def generate_immunization_alerts(db: Session, today: Optional[date] = None) -> dict:
    """
    Same lifecycle as generate_credential_alerts, for active children's
    immunization records: 90/60/30-day warnings, a critical alert once a
    record has lapsed, and auto-resolve when a newer dose is recorded or the
    child is no longer enrolled.
    """
    from app.models.child import Child
    from app.models.compliance import ImmunizationRecord

    today = today or date.today()
    children = {c.id: c for c in db.query(Child).filter(Child.is_active == True).all()}  # noqa: E712
    records = (
        db.query(ImmunizationRecord)
        .filter(ImmunizationRecord.child_id.in_(list(children)))
        .all()
        if children else []
    )

    wanted: Dict[str, dict] = {}
    for (child_id, _), rec in _latest_immunizations(records).items():
        exp = rec.expiration_date
        if exp is None:
            continue
        days = (exp - today).days
        child = children[child_id]
        name = f"{child.first_name} {child.last_name}"
        if days < 0:
            alert_type, severity = ALERT_IMMUNIZATION_EXPIRED, "critical"
            desc = f"{name}'s {rec.vaccine_name} immunization record expired on {exp.isoformat()}"
        else:
            window = warning_window(days)
            if window is None:
                continue
            alert_type, severity = ALERT_IMMUNIZATION_EXPIRING, WINDOW_SEVERITY[window]
            desc = f"{name}'s {rec.vaccine_name} immunization record expires on {exp.isoformat()} ({days} days)"
        wanted[f"{alert_type}:{rec.id}"] = {
            "alert_type": alert_type,
            "entity_type": "immunization_record",
            "entity_id": rec.id,
            "description": desc,
            "due_date": exp,
            "severity": severity,
        }

    open_alerts = (
        db.query(ComplianceAlert)
        .filter(
            ComplianceAlert.alert_type.in_(IMMUNIZATION_ALERT_TYPES),
            ComplianceAlert.is_resolved == False,  # noqa: E712
        )
        .all()
    )
    existing = {f"{a.alert_type}:{a.entity_id}": a for a in open_alerts}

    created = updated = resolved = 0
    for key, fields in wanted.items():
        alert = existing.pop(key, None)
        if alert is None:
            db.add(ComplianceAlert(**fields, is_resolved=False))
            created += 1
        elif (alert.severity, alert.description, alert.due_date) != (
            fields["severity"], fields["description"], fields["due_date"]
        ):
            alert.severity = fields["severity"]
            alert.description = fields["description"]
            alert.due_date = fields["due_date"]
            updated += 1

    now = datetime.utcnow()
    for alert in existing.values():
        alert.is_resolved = True
        alert.resolved_at = now
        resolved += 1

    db.commit()
    return {
        "checked_on": today.isoformat(),
        "children_checked": len(children),
        "alerts_created": created,
        "alerts_updated": updated,
        "alerts_resolved": resolved,
        "open_immunization_alerts": len(wanted),
    }
