from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import date, timedelta
from uuid import UUID

from app.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.child import Child, Parent, ChildParent
from app.models.communication import DailyReport
from app.models.daily_operations import Activity, Attendance
from app.models.health_safety import IncidentReport
from app.services.custody import portal_allowed
from app.services.family_comms import absences_between
from app.services.media import signed_url, stored_path
from app.services.parent_privacy import LICENSING_STATEMENT, Redactor, caregiver, feed_cutoff

router = APIRouter()


def school_dict(child) -> dict:
    from app.api.v1.endpoints.parent_comms import school_dict as _sd  # avoid a circular import
    return _sd(child)


def _get_parent_records(db: Session, current_user: User):
    """
    Resolve the parent user to their Parent record(s).

    Ownership is by the account link (Parent.user_id), set when the parent
    activates their invite code. Parent.email is not unique, so matching on it
    could hand one family's records to another; it is used only as a fallback
    for legacy accounts created before user_id existed, and only when exactly
    one unlinked Parent record has that email.
    """
    linked = db.query(Parent).filter(Parent.user_id == current_user.id).all()
    if linked:
        return linked
    legacy = (
        db.query(Parent)
        .filter(Parent.email == current_user.email, Parent.user_id.is_(None))
        .all()
    )
    if len(legacy) == 1:
        return legacy
    return []


def _get_parent_children(db: Session, current_user: User):
    """Resolve current user -> Parent record(s) -> linked, active Child rows."""
    if current_user.role != "parent":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Parent access only")
    parents = _get_parent_records(db, current_user)
    if not parents:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No parent profile found for this account")
    parent_ids = [p.id for p in parents]
    # Custody-first (#26): a revoked guardian link hides the child completely.
    child_ids = [
        cp.child_id
        for cp in db.query(ChildParent).filter(ChildParent.parent_id.in_(parent_ids)).all()
        if portal_allowed(cp)
    ]
    if not child_ids:
        return []
    return db.query(Child).filter(Child.id.in_(child_ids), Child.is_active == True).all()


def _verify_child_access(db: Session, current_user: User, child_id: UUID) -> Child:
    """Raise 403 if the current parent user doesn't have access to this child."""
    children = _get_parent_children(db, current_user)
    child = next((c for c in children if c.id == child_id), None)
    if not child:
        # A revoked guardian gets 404, as if the child did not exist (#26).
        parent_ids = [p.id for p in _get_parent_records(db, current_user)]
        revoked = db.query(ChildParent).filter(
            ChildParent.parent_id.in_(parent_ids), ChildParent.child_id == child_id
        ).first() if parent_ids else None
        if revoked is not None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this child's records")
    return child


@router.get("/children")
async def get_my_children(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get children linked to the current parent account."""
    children = _get_parent_children(db, current_user)
    today = date.today()
    absent_today = {
        a.child_id: {"id": str(a.id), "reason": a.reason, "end_date": a.end_date.isoformat()}
        for a in absences_between(db, today, today, [c.id for c in children])
    }
    child_ids = [c.id for c in children]
    attendance_by_child = {
        a.child_id: a
        for a in db.query(Attendance).filter(
            Attendance.child_id.in_(child_ids or [None]),
            Attendance.attendance_date == today,
        ).all()
    } if child_ids else {}
    reports_by_child = {
        r.child_id: r
        for r in db.query(DailyReport).filter(
            DailyReport.child_id.in_(child_ids or [None]),
            DailyReport.report_date == today,
        ).all()
    } if child_ids else {}
    result = []
    for c in children:
        attendance = attendance_by_child.get(c.id)
        report = reports_by_child.get(c.id)
        result.append({
            "id": str(c.id),
            "first_name": c.first_name,
            "last_name": c.last_name,
            "date_of_birth": c.date_of_birth.isoformat(),
            "photo_url": c.photo_url,
            "today_mood": report.overall_mood if report else None,
            "today_checked_in": attendance is not None,
            "today_checked_out": attendance.check_out_time is not None if attendance else False,
            "today_absent": absent_today.get(c.id),
            "school": school_dict(c),
        })
    return result


@router.get("/children/{child_id}/reports")
async def get_child_reports(
    child_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get last 14 days of daily reports for a child (parent-access only)."""
    _verify_child_access(db, current_user, child_id)
    since = date.today() - timedelta(days=14)
    reports = (
        db.query(DailyReport)
        .filter(DailyReport.child_id == child_id, DailyReport.report_date >= since)
        .order_by(DailyReport.report_date.desc())
        .all()
    )
    redactor = Redactor(db, _get_parent_children(db, current_user))
    out = []
    for r in reports:
        item = {
            "id": str(r.id),
            "report_date": r.report_date.isoformat(),
            "ai_generated_summary": r.ai_generated_summary,
            "overall_mood": r.overall_mood,
            "custom_notes": r.custom_notes,
            "activities_summary": r.activities_summary,
        }
        redactor.redact_fields(item, ("ai_generated_summary", "custom_notes"))
        out.append(item)
    return out


@router.get("/children/{child_id}/attendance")
async def get_child_attendance(
    child_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get last 7 days of attendance for a child (parent-access only)."""
    _verify_child_access(db, current_user, child_id)
    since = date.today() - timedelta(days=7)
    records = (
        db.query(Attendance)
        .filter(Attendance.child_id == child_id, Attendance.attendance_date >= since)
        .order_by(Attendance.attendance_date.desc())
        .all()
    )
    return [
        {
            "id": str(a.id),
            "attendance_date": a.attendance_date.isoformat(),
            "check_in_time": a.check_in_time.strftime("%H:%M") if a.check_in_time else None,
            "check_out_time": a.check_out_time.strftime("%H:%M") if a.check_out_time else None,
            "picked_up_by": a.check_out_by_name,
        }
        for a in records
    ]


@router.post("/children/{child_id}/attendance/{attendance_id}/dispute")
async def dispute_pickup(
    child_id: UUID,
    attendance_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """A parent does not recognize a pickup. The child stays recorded as checked out; the director is alerted."""
    _verify_child_access(db, current_user, child_id)
    attendance = db.query(Attendance).filter(Attendance.id == attendance_id, Attendance.child_id == child_id).first()
    if attendance is None or not attendance.check_out_time:
        raise HTTPException(status_code=404, detail="That pickup was not found.")
    from app.models.audit import AuditLog
    db.add(AuditLog(
        actor_id=current_user.id, action="pickup_disputed", entity_type="attendance", entity_id=attendance.id,
        child_id=child_id, reason="Parent does not recognize this pickup",
    ))
    db.commit()
    return {"detail": "Call the daycare immediately."}


@router.get("/children/{child_id}/activities")
async def get_child_activities(
    child_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Last 7 days of activity entries for a child (#27, #29, #30).
    An entry appears PARENT_FEED_DELAY_MINUTES after staff log it. Other
    children's names are redacted, and the caregiver shows as first name and
    role only. Photos come as watermarked, 15-minute signed links (#28).
    """
    _verify_child_access(db, current_user, child_id)
    since = date.today() - timedelta(days=7)
    rows = (
        db.query(Activity, User)
        .outerjoin(User, User.id == Activity.logged_by)
        .filter(
            Activity.child_id == child_id,
            Activity.activity_date >= since,
            Activity.created_at <= feed_cutoff(),
        )
        .order_by(Activity.activity_time.desc())
        .all()
    )
    redactor = Redactor(db, _get_parent_children(db, current_user))
    out = []
    for a, staff in rows:
        item = {
            "id": str(a.id),
            "activity_date": a.activity_date.isoformat(),
            "activity_time": a.activity_time.isoformat() if a.activity_time else None,
            "activity_type": a.activity_type,
            "meal_type": a.meal_type,
            "activity_name": a.activity_name,
            "description": a.description,
            "notes": a.notes,
            "mood": a.mood,
            "duration_minutes": a.duration_minutes,
            # Watermarked with this parent's account id, link expires in 15 min (#28).
            "photo_url": signed_url(a.photo_url, viewer_id=current_user.id, watermark=True) if stored_path(a.photo_url) else None,
            "logged_by": caregiver(staff),
        }
        redactor.redact_fields(item, ("activity_name", "description", "notes"))
        out.append(item)
    return out


@router.get("/children/{child_id}/incidents")
async def get_child_incidents(
    child_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Incident reports for a child from the last 12 months (#29).
    Only incidents staff have marked as parent-notified are shown, so a report
    is reviewed before a parent reads it. Other children's names are replaced
    with "[another child]"; witnesses and staff signatures are never shown.
    """
    _verify_child_access(db, current_user, child_id)
    since = date.today() - timedelta(days=365)
    rows = (
        db.query(IncidentReport, User)
        .outerjoin(User, User.id == IncidentReport.reported_by)
        .filter(
            IncidentReport.child_id == child_id,
            IncidentReport.incident_date >= since,
            IncidentReport.parent_notified == True,  # noqa: E712
        )
        .order_by(IncidentReport.incident_date.desc(), IncidentReport.incident_time.desc())
        .all()
    )
    redactor = Redactor(db, _get_parent_children(db, current_user))
    out = []
    for r, staff in rows:
        item = {
            "id": str(r.id),
            "incident_date": r.incident_date.isoformat(),
            "incident_time": r.incident_time.strftime("%H:%M") if r.incident_time else None,
            "incident_type": r.incident_type,
            "description": r.description,
            "circumstances": r.circumstances,
            "injury_description": r.injury_description,
            "body_part_affected": r.body_part_affected,
            "action_taken": r.action_taken,
            "parent_notified_at": r.parent_notified_at.isoformat() if r.parent_notified_at else None,
            "reported_by": caregiver(staff),
        }
        item["other_children_mentioned"] = redactor.redact_fields(
            item, ("description", "circumstances", "injury_description", "action_taken")
        ) > 0
        out.append(item)
    return out


@router.get("/caregivers")
async def get_caregivers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Caregivers parents may know about (#30): first name and role title only.
    No last names, contact details, photos or schedules.
    """
    _get_parent_children(db, current_user)  # parent-only, must have a profile
    staff = (
        db.query(User)
        .filter(User.role.in_(("admin", "staff")), User.is_active == True)  # noqa: E712
        .order_by(User.first_name)
        .all()
    )
    return {"statement": LICENSING_STATEMENT, "caregivers": [caregiver(u) for u in staff]}
