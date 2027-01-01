# Attendance Management Endpoints
# ============================================

from datetime import date, datetime, time
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.models.daily_operations import Attendance
from app.models.child import Child, ChildParent, Parent
from app.models.pickup_record import AttendanceAcknowledgment
from app.models.user import User
from app.models.audit import AuditLog
from app.schemas.daily_operations import (
    AttendanceCreate,
    AttendanceCheckOut,
    AttendanceResponse,
)
from app.core.security import get_current_user
from app.core.client_ip import client_ip
from app.services.pickup import authorize_release
from app.services import initials as initials_service
from app.core.config import settings
from app.core.security import verify_password
from app.core.throttle import password_throttle
from app.services import push
import json


def _stamp(db: Session, records):
    rows = records if isinstance(records, list) else [records]
    ids = [r.id for r in rows]
    found = set()
    if ids:
        found = {
            row[0] for row in db.query(AttendanceAcknowledgment.attendance_id).filter(
                AttendanceAcknowledgment.attendance_id.in_(ids),
                AttendanceAcknowledgment.event == "check_out",
            )
        }
    for record in rows:
        record.has_pickup_initials = record.id in found
    return records


def _record_initials(db, attendance, data: AttendanceCheckOut, person_name: str, user: User, request: Request) -> None:
    has_initials = bool(data.initials_method)
    has_override = bool(data.initials_override_reason)
    if has_initials and has_override:
        raise HTTPException(status_code=422, detail="Send initials or an override, not both.")
    if not has_initials and not has_override:
        if settings.REQUIRE_PICKUP_INITIALS:
            raise HTTPException(
                status_code=422,
                detail="Pickup initials are required. Reload the kiosk or attendance screen and try again.",
            )
        return

    method = "override"
    strokes = None
    typed = None
    override_reason = None
    override_note = None
    if has_initials:
        if data.initials_method == "typed":
            typed = initials_service.typed_initials(data.initials_text)
            method = "typed"
        elif data.initials_method == "drawn":
            strokes = initials_service.drawn_initials(data.initials_strokes)
            method = "drawn"
        else:
            raise HTTPException(status_code=422, detail="Initials must be drawn or typed.")
    else:
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Only the director can record a pickup without initials.")
        if data.initials_override_reason not in initials_service.OVERRIDE_REASONS:
            raise HTTPException(status_code=422, detail="Choose why the pickup person did not initial.")
        override_note = initials_service.require_override_note(data.initials_override_reason, data.initials_override_note)
        password_throttle.check(user.email, client_ip(request))
        if not data.initials_override_password or not verify_password(data.initials_override_password, user.password_hash):
            password_throttle.failed(user.email, client_ip(request))
            raise HTTPException(status_code=403, detail="That password is not right.")
        password_throttle.succeeded(user.email, client_ip(request))
        override_reason = data.initials_override_reason

    if data.source and data.source not in initials_service.SOURCES:
        raise HTTPException(status_code=422, detail="Unknown check-out source.")

    relationship = None
    authorization = "paper" if attendance.pickup_override_reason else ("pass" if attendance.pickup_pass_id else "guardian")
    if data.guardian_id:
        link = db.query(ChildParent).filter(
            ChildParent.child_id == attendance.child_id, ChildParent.parent_id == data.guardian_id
        ).first()
        relationship = link.relationship_type if link else None

    db.add(AttendanceAcknowledgment(
        attendance_id=attendance.id,
        child_id=attendance.child_id,
        event="check_out",
        method=method,
        strokes=strokes,
        typed_initials=typed,
        person_name=person_name,
        person_relationship=relationship,
        guardian_id=data.guardian_id,
        pickup_pass_id=attendance.pickup_pass_id,
        authorization=authorization,
        id_check=attendance.pickup_id_check,
        left_by=attendance.pickup_left_by,
        staff_id=user.id,
        staff_name=f"{user.first_name} {user.last_name}",
        recorded_at=datetime.utcnow(),
        source=data.source,
        device_id=initials_service.clean_device_id(data.device_id),
        device_label=(data.device_label or "").strip() or None,
        user_agent=(request.headers.get("user-agent") or "")[:255] or None,
        override_reason=override_reason,
        override_note=override_note,
        override_staff_id=user.id if override_reason else None,
        statement_version=initials_service.STATEMENT_VERSION,
    ))
    db.add(AuditLog(
        actor_id=user.id,
        action="pickup_initials_override" if override_reason else "pickup_checked_out",
        entity_type="attendance",
        entity_id=attendance.id,
        child_id=attendance.child_id,
        new_value=json.dumps({"person": person_name, "method": method}),
        reason=override_note or override_reason or "Pickup recorded",
    ))

router = APIRouter()


@router.post("/check-in", response_model=AttendanceResponse, status_code=status.HTTP_201_CREATED)
async def check_in_child(
    attendance_data: AttendanceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Check in a child for the day.
    Records who dropped off the child and the check-in time.
    """
    # Verify child exists
    child = db.query(Child).filter(Child.id == attendance_data.child_id).first()
    if not child:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Child with ID {attendance_data.child_id} not found"
        )

    # Check if child is active
    if not child.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot check in inactive child"
        )

    # Check if already checked in today
    today = date.today()
    existing = db.query(Attendance).filter(
        and_(
            Attendance.child_id == attendance_data.child_id,
            Attendance.attendance_date == today
        )
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Child already checked in today at {existing.check_in_time}"
        )

    # Create attendance record
    new_attendance = Attendance(
        child_id=attendance_data.child_id,
        attendance_date=today,
        check_in_time=attendance_data.check_in_time,
        check_in_by_name=attendance_data.check_in_by_name,
        check_in_signature_url=attendance_data.check_in_signature_url,
        notes=attendance_data.notes,
        recorded_by=current_user.id
    )

    db.add(new_attendance)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(Attendance).filter(
            and_(
                Attendance.child_id == attendance_data.child_id,
                Attendance.attendance_date == today
            )
        ).first()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Child already checked in today at {existing.check_in_time}" if existing else "Child already checked in today"
        )
    db.refresh(new_attendance)
    push.child_checked_in(db, child, new_attendance.check_in_time)

    return new_attendance


@router.patch("/{attendance_id}/check-out", response_model=AttendanceResponse)
async def check_out_child(
    attendance_id: UUID,
    checkout_data: AttendanceCheckOut,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Check out a child at the end of the day.
    Records who picked up the child and calculates late pickup if applicable.
    """
    attendance = db.query(Attendance).filter(Attendance.id == attendance_id).first()

    if not attendance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Attendance record with ID {attendance_id} not found"
        )

    # Check if already checked out
    if attendance.check_out_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Child already checked out at {attendance.check_out_time}"
        )

    # Custody first (#26), then: a guardian who may pick up, or someone a guardian signed for.
    picked_up_by = authorize_release(
        db, attendance, name=checkout_data.check_out_by_name, pass_id=checkout_data.pickup_pass_id,
        id_check=checkout_data.pickup_id_check, left_by=checkout_data.pickup_left_by,
        override_reason=checkout_data.override_reason, override_password=checkout_data.override_password,
        user=current_user, ip=client_ip(request), guardian_id=checkout_data.guardian_id,
    )
    _record_initials(db, attendance, checkout_data, picked_up_by, current_user, request)

    # Update checkout information
    attendance.check_out_time = checkout_data.check_out_time
    attendance.check_out_by_name = picked_up_by
    attendance.check_out_signature_url = checkout_data.check_out_signature_url

    # Append checkout notes to existing notes
    if checkout_data.notes:
        if attendance.notes:
            attendance.notes += f"\n[Checkout] {checkout_data.notes}"
        else:
            attendance.notes = checkout_data.notes

    # Calculate late pickup
    # Assuming standard pickup time is 6:00 PM (18:00)
    standard_pickup = time(18, 0)  # 6:00 PM

    if checkout_data.check_out_time > standard_pickup:
        # Calculate minutes late
        checkout_datetime = datetime.combine(date.today(), checkout_data.check_out_time)
        standard_datetime = datetime.combine(date.today(), standard_pickup)
        late_minutes = int((checkout_datetime - standard_datetime).total_seconds() / 60)

        # Apply grace period
        if late_minutes > settings.LATE_PICKUP_GRACE_MINUTES:
            attendance.is_late_pickup = True
            attendance.late_pickup_minutes = late_minutes - settings.LATE_PICKUP_GRACE_MINUTES

    db.commit()
    db.refresh(attendance)
    child = db.get(Child, attendance.child_id)
    if child is not None:
        someone_else = attendance.pickup_pass_id or attendance.pickup_override_reason
        push.child_checked_out(db, child, attendance.check_out_time, attendance.check_out_by_name if someone_else else None)
        db.refresh(attendance)

    return _stamp(db, attendance)


@router.get("/", response_model=List[AttendanceResponse])
async def get_attendance_records(
    attendance_date: Optional[date] = Query(None, description="Filter by specific date"),
    start_date: Optional[date] = Query(None, description="On or after this date"),
    end_date: Optional[date] = Query(None, description="On or before this date"),
    child_id: Optional[UUID] = Query(None, description="Filter by child ID"),
    checked_out: Optional[bool] = Query(None, description="Filter by checkout status"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=2000, description="Items per page"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get attendance records with optional filtering.
    """
    query = db.query(Attendance)

    # Apply filters
    if attendance_date:
        query = query.filter(Attendance.attendance_date == attendance_date)

    if start_date:
        query = query.filter(Attendance.attendance_date >= start_date)

    if end_date:
        query = query.filter(Attendance.attendance_date <= end_date)

    if child_id:
        query = query.filter(Attendance.child_id == child_id)

    if checked_out is not None:
        if checked_out:
            query = query.filter(Attendance.check_out_time.isnot(None))
        else:
            query = query.filter(Attendance.check_out_time.is_(None))

    # Apply pagination
    offset = (page - 1) * page_size
    records = query.order_by(Attendance.attendance_date.desc(), Attendance.check_in_time.desc())\
                   .offset(offset)\
                   .limit(page_size)\
                   .all()

    return _stamp(db, records)


@router.get("/today", response_model=List[AttendanceResponse])
async def get_today_attendance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get all attendance records for today.
    Useful for displaying current attendance on dashboard.
    """
    today = date.today()
    records = db.query(Attendance)\
        .filter(Attendance.attendance_date == today)\
        .order_by(Attendance.check_in_time)\
        .all()

    return _stamp(db, records)


@router.get("/today/checked-in", response_model=List[AttendanceResponse])
async def get_currently_checked_in(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get all children currently checked in (not yet checked out today).
    """
    today = date.today()
    records = db.query(Attendance)\
        .filter(
            and_(
                Attendance.attendance_date == today,
                Attendance.check_out_time.is_(None)
            )
        )\
        .order_by(Attendance.check_in_time)\
        .all()

    return _stamp(db, records)


@router.get("/child/{child_id}", response_model=List[AttendanceResponse])
async def get_child_attendance_history(
    child_id: UUID,
    start_date: Optional[date] = Query(None, description="Start date"),
    end_date: Optional[date] = Query(None, description="End date"),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get attendance history for a specific child.
    """
    # Verify child exists
    child = db.query(Child).filter(Child.id == child_id).first()
    if not child:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Child with ID {child_id} not found"
        )

    query = db.query(Attendance).filter(Attendance.child_id == child_id)

    # Apply date filters
    if start_date:
        query = query.filter(Attendance.attendance_date >= start_date)
    if end_date:
        query = query.filter(Attendance.attendance_date <= end_date)

    # Apply pagination
    offset = (page - 1) * page_size
    records = query.order_by(Attendance.attendance_date.desc())\
                   .offset(offset)\
                   .limit(page_size)\
                   .all()

    return _stamp(db, records)


@router.get("/{attendance_id}/acknowledgment")
async def get_pickup_acknowledgment(
    attendance_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Staff detail for one check-out, including the initials drawing."""
    if current_user.role not in ("admin", "staff"):
        raise HTTPException(status_code=403, detail="Staff only")
    row = db.query(AttendanceAcknowledgment).filter(
        AttendanceAcknowledgment.attendance_id == attendance_id,
        AttendanceAcknowledgment.event == "check_out",
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="No pickup initials were recorded for this check-out.")
    return {
        "id": str(row.id),
        "attendance_id": str(row.attendance_id),
        "method": row.method,
        "strokes": row.strokes,
        "typed_initials": row.typed_initials,
        "person_name": row.person_name,
        "person_relationship": row.person_relationship,
        "authorization": row.authorization,
        "staff_name": row.staff_name,
        "recorded_at": row.recorded_at.isoformat() + "Z",
        "override_reason": row.override_reason,
        "override_note": row.override_note,
        "statement_version": row.statement_version,
    }


@router.get("/daily-sheet")
async def daily_sheet(
    day: date = Query(default_factory=date.today),
    end: Optional[date] = Query(None),
    child_id: Optional[UUID] = Query(None),
    export: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Daily sign-in/sign-out sheet for a licensing visit. Drawings stay off the CSV."""
    if export == "csv" and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only the director can export the daily sheet.")
    last = end or day
    query = db.query(Attendance).filter(Attendance.attendance_date >= day, Attendance.attendance_date <= last)
    if child_id:
        query = query.filter(Attendance.child_id == child_id)
    rows = query.order_by(Attendance.attendance_date, Attendance.check_in_time).all()
    acks = {
        a.attendance_id: a
        for a in db.query(AttendanceAcknowledgment).filter(
            AttendanceAcknowledgment.attendance_id.in_([r.id for r in rows] or [UUID(int=0)]),
            AttendanceAcknowledgment.event == "check_out",
        )
    }
    children = {c.id: c for c in db.query(Child).filter(Child.id.in_([r.child_id for r in rows] or [UUID(int=0)]))}
    present = sum(1 for r in rows if r.attendance_date == date.today() and r.check_out_time is None)
    sheet = []
    for r in rows:
        child = children.get(r.child_id)
        ack = acks.get(r.id)
        if ack is None:
            initials = "Not collected" if r.check_out_time else ""
        elif ack.method == "typed":
            initials = ack.typed_initials
        elif ack.method == "drawn":
            initials = "drawn"
        else:
            initials = "Staff recorded — pickup person did not initial"
        sheet.append({
            "record_id": str(r.id),
            "date": r.attendance_date.isoformat(),
            "child": f"{child.first_name} {child.last_name}" if child else "",
            "arrived": r.check_in_time.strftime("%H:%M"),
            "dropped_off_by": r.check_in_by_name,
            "departed": r.check_out_time.strftime("%H:%M") if r.check_out_time else "Still here",
            "picked_up_by": r.check_out_by_name or "",
            "relationship": ack.person_relationship if ack else "",
            "initials": initials,
            "staff": ack.staff_name if ack else "",
            "id_check": r.pickup_id_check or "",
            "left_by": r.pickup_left_by or "",
            "notes": "override" if ack and ack.method == "override" else "",
        })
    if export == "csv":
        import csv
        import io
        from fastapi.responses import StreamingResponse
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(sheet[0].keys()) if sheet else ["record_id"])
        writer.writeheader()
        writer.writerows(sheet)
        buf.seek(0)
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv")
    return {
        "center": "Netta's Bounce Around Daycare",
        "confidential": True,
        "present": present,
        "printed_at": datetime.utcnow().isoformat() + "Z",
        "rows": sheet,
    }


@router.get("/{attendance_id}", response_model=AttendanceResponse)
async def get_attendance_record(
    attendance_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get a specific attendance record by ID.
    """
    attendance = db.query(Attendance).filter(Attendance.id == attendance_id).first()

    if not attendance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Attendance record with ID {attendance_id} not found"
        )

    return _stamp(db, attendance)


@router.delete("/{attendance_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_attendance_record(
    attendance_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Delete an attendance record.
    Only admins can delete attendance records for compliance reasons.
    """
    # Check if user is admin
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can delete attendance records"
        )

    attendance = db.query(Attendance).filter(Attendance.id == attendance_id).first()

    if not attendance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Attendance record with ID {attendance_id} not found"
        )

    if db.query(AttendanceAcknowledgment.id).filter(AttendanceAcknowledgment.attendance_id == attendance.id).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This attendance record has a pickup acknowledgment and cannot be deleted.",
        )

    db.delete(attendance)
    db.commit()

    return None


@router.get("/late-pickups/", response_model=List[AttendanceResponse])
async def get_late_pickups(
    start_date: Optional[date] = Query(None, description="Start date"),
    end_date: Optional[date] = Query(None, description="End date"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get all late pickup incidents.
    Useful for billing and compliance tracking.
    """
    query = db.query(Attendance).filter(Attendance.is_late_pickup == True)

    # Apply date filters
    if start_date:
        query = query.filter(Attendance.attendance_date >= start_date)
    if end_date:
        query = query.filter(Attendance.attendance_date <= end_date)

    records = query.order_by(Attendance.attendance_date.desc()).all()

    return _stamp(db, records)
