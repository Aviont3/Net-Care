"""Access anomaly alerts and log retention (#31).

scan_access() looks at recent access_log rows and raises a ComplianceAlert for:
  * bulk_record_access: one account opened ACCESS_ALERT_BULK_CHILDREN or more
    different children within an hour (a copied roster, a shared login).
  * off_hours_sensitive_access: medications, incidents, custody or a data
    export opened outside BUSINESS_HOURS_START..END, center local time.

At most one open alert per account per type per day, so a re-run is safe.
purge_old_access_logs() deletes rows past ACCESS_LOG_RETENTION_DAYS.
Run both from scripts/scan_access.py (cron) or POST /api/v1/audit/access-log/scan.
"""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit import AccessLog
from app.models.compliance_monitoring import ComplianceAlert
from app.models.user import User

BULK = "bulk_record_access"
OFF_HOURS = "off_hours_sensitive_access"
ACCESS_ALERT_TYPES = (BULK, OFF_HOURS)


def center_zone() -> ZoneInfo:
    # CENTER_TIMEZONE arrives with the enrollment CRM; Illinois until then.
    return ZoneInfo(getattr(settings, "CENTER_TIMEZONE", None) or "America/Chicago")


def local_hour(utc_naive: datetime) -> int:
    return utc_naive.replace(tzinfo=timezone.utc).astimezone(center_zone()).hour


def off_hours(utc_naive: datetime) -> bool:
    hour = local_hour(utc_naive)
    return hour < settings.BUSINESS_HOURS_START or hour >= settings.BUSINESS_HOURS_END


def _already_open(db: Session, alert_type: str, user_id, day: date) -> bool:
    return (
        db.query(ComplianceAlert.id)
        .filter(
            ComplianceAlert.alert_type == alert_type,
            ComplianceAlert.entity_id == user_id,
            ComplianceAlert.is_resolved.is_(False),
            ComplianceAlert.due_date == day,
        )
        .first()
        is not None
    )


def _name(db: Session, user_id) -> str:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return "Unknown account"
    return f"{user.first_name} {user.last_name} ({user.role})"


def scan_access(db: Session, now: datetime | None = None, lookback_hours: int = 24) -> list[ComplianceAlert]:
    now = now or datetime.utcnow()
    since = now - timedelta(hours=lookback_hours)
    created: list[ComplianceAlert] = []

    rows = (
        db.query(AccessLog.user_id, AccessLog.child_id, AccessLog.created_at, AccessLog.path, AccessLog.is_sensitive)
        .filter(AccessLog.created_at >= since, AccessLog.user_id.isnot(None), AccessLog.status_code < 400)
        .order_by(AccessLog.created_at)
        .all()
    )

    # Bulk: sliding one-hour window of distinct children per account.
    by_user: dict = {}
    for user_id, child_id, created_at, _path, _sensitive in rows:
        if child_id is not None:
            by_user.setdefault(user_id, []).append((created_at, child_id))
    for user_id, hits in by_user.items():
        start = 0
        peak = 0
        for end in range(len(hits)):
            while hits[end][0] - hits[start][0] > timedelta(hours=1):
                start += 1
            peak = max(peak, len({c for _, c in hits[start:end + 1]}))
        if peak >= settings.ACCESS_ALERT_BULK_CHILDREN and not _already_open(db, BULK, user_id, now.date()):
            alert = ComplianceAlert(
                alert_type=BULK,
                entity_type="staff",
                entity_id=user_id,
                description=(
                    f"{_name(db, user_id)} opened {peak} different children's records "
                    f"within one hour. Check that this was expected."
                ),
                due_date=now.date(),
                severity="high",
            )
            db.add(alert)
            created.append(alert)

    # Off-hours sensitive access: one alert per account, listing the paths.
    late: dict = {}
    for user_id, _child_id, created_at, path, sensitive in rows:
        if sensitive and off_hours(created_at):
            late.setdefault(user_id, []).append((created_at, path))
    for user_id, hits in late.items():
        if _already_open(db, OFF_HOURS, user_id, now.date()):
            continue
        first = hits[0][0].replace(tzinfo=timezone.utc).astimezone(center_zone())
        sample = ", ".join(sorted({p for _, p in hits})[:3])
        alert = ComplianceAlert(
            alert_type=OFF_HOURS,
            entity_type="staff",
            entity_id=user_id,
            description=(
                f"{_name(db, user_id)} opened {len(hits)} sensitive record(s) outside business hours, "
                f"first at {first:%b %d %I:%M %p}: {sample}"
            ),
            due_date=now.date(),
            severity="medium",
        )
        db.add(alert)
        created.append(alert)

    db.commit()
    return created


def purge_old_access_logs(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.utcnow()
    cutoff = now - timedelta(days=settings.ACCESS_LOG_RETENTION_DAYS)
    deleted = db.query(AccessLog).filter(AccessLog.created_at < cutoff).delete(synchronize_session=False)
    db.commit()
    return deleted


def access_summary(db: Session, since: datetime) -> list[dict]:
    """Per-account counts for the director's access-log view."""
    q = (
        db.query(
            AccessLog.user_id,
            func.count(AccessLog.id),
            func.count(func.distinct(AccessLog.child_id)),
            func.max(AccessLog.created_at),
        )
        .filter(AccessLog.created_at >= since, AccessLog.user_id.isnot(None))
        .group_by(AccessLog.user_id)
        .all()
    )
    return [
        {"user_id": u, "requests": n, "children": c, "last_seen": last}
        for u, n, c, last in q
    ]
