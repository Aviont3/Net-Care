# Pickup Approval Endpoints
# ============================================
# A parent signs, on their own phone, for someone else to pick up. The rules
# live in app/services/pickup.py.

from datetime import date, datetime, timedelta
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.parent_portal import _get_parent_children, _get_parent_records, _verify_child_access
from app.core.config import settings
from app.core.security import get_current_user
from app.database import get_db
from app.models.child import Child
from app.models.daily_operations import Attendance
from app.models.pickup import PickupPass
from app.models.user import User
from app.schemas.pickup import CodeLookup, PassCreate, PickupRequest, Signature, SignRequest
from app.services import pickup, push
from app.services.custody import blocked_guardian_alert, same_name
from app.services.email_service import send_email

parent_router = APIRouter()
staff_router = APIRouter()

HISTORY_DAYS = 30


# ── Parent portal ────────────────────────────────────────────────────────

def _signing_parent(db: Session, user: User, child_id: UUID):
    """This account's guardian link that may sign for the child, or 403/404."""
    _verify_child_access(db, user, child_id)
    link = pickup.link_between(db, [p.id for p in _get_parent_records(db, user)], child_id)
    if link is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Please call the center to arrange this pickup.")
    return link


def _refuse_blocked_person(db: Session, child_id: UUID, name: str) -> None:
    # Say nothing about custody here: the reader may not know, or may be the reason.
    if blocked_guardian_alert(db, child_id, name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Please call the center to arrange this pickup.")


def _signature_parts(user: User, signature: Signature):
    if signature.strokes:
        return f"{user.first_name} {user.last_name}", signature.strokes
    if not same_name(signature.typed_name, f"{user.first_name} {user.last_name}"):
        raise HTTPException(status_code=422, detail=f"Type your name as {user.first_name} {user.last_name} to sign.")
    return signature.typed_name, None


def _parent_view(rows: List[PickupPass], user: User, children: dict) -> List[dict]:
    """One entry per signature: siblings signed for together are shown together."""
    batches: dict = {}
    for p in rows:
        batches.setdefault(p.batch_id, []).append(p)
    out = []
    for batch_id, group in batches.items():
        p = group[0]
        mine = p.signed_by_user_id == user.id
        out.append({
            "id": str(batch_id),
            "status": "expired" if p.status in ("approved", "requested") and p.end_date < date.today() else p.status,
            "children": [{"id": str(x.child_id), "first_name": children[x.child_id].first_name} for x in group],
            "person_name": p.person_name,
            "person_relationship": p.person_relationship,
            "pickup_frequency": p.pickup_frequency or "occasional",
            "start_date": p.start_date.isoformat(),
            "end_date": p.end_date.isoformat(),
            "signed_by": p.signed_name,
            "signed_by_me": mine,
            # Another guardian sees that a pickup is arranged, not the code or phone number.
            "pickup_code": p.pickup_code if mine and p.status == "approved" else None,
            "person_phone": p.person_phone if mine else None,
            "note": p.note if mine else None,
        })
    return out


def _my_rows(db: Session, user: User, *criteria):
    children = {c.id: c for c in _get_parent_children(db, user)}
    rows = (
        db.query(PickupPass)
        .filter(PickupPass.child_id.in_(list(children)), *criteria)
        .order_by(PickupPass.created_at.desc())
        .all()
    ) if children else []
    return rows, children


@parent_router.get("")
async def my_passes(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Requests waiting for a signature, upcoming pickups, and the last 30 days."""
    rows, children = _my_rows(db, current_user, PickupPass.end_date >= date.today() - timedelta(days=HISTORY_DAYS))
    parent_ids = [p.id for p in _get_parent_records(db, current_user)]
    can_sign = [str(cid) for cid in children if pickup.link_between(db, parent_ids, cid)]
    return {"can_sign_for": can_sign, "passes": _parent_view(rows, current_user, children)}


@parent_router.post("", status_code=status.HTTP_201_CREATED)
async def create_pass(body: PassCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    today = date.today()
    if body.start_date < today or body.end_date < body.start_date:
        raise HTTPException(status_code=422, detail="Pick today or a later date.")
    if (body.end_date - body.start_date).days >= pickup.MAX_PASS_DAYS:
        raise HTTPException(status_code=422, detail=f"One signature covers up to {pickup.MAX_PASS_DAYS} days.")
    links = {cid: _signing_parent(db, current_user, cid) for cid in dict.fromkeys(body.child_ids)}
    for cid in links:
        _refuse_blocked_person(db, cid, body.person_name)
    name, strokes = _signature_parts(current_user, body.signature)

    batch_id, code, rows = pickup.new_batch_id(), pickup.new_code(db), []
    for cid, link in links.items():
        p = PickupPass(
            batch_id=batch_id, child_id=cid, status="approved", person_name=body.person_name,
            person_relationship=(body.person_relationship or "").strip() or None,
            person_phone=(body.person_phone or "").strip() or None, note=(body.note or "").strip() or None,
            pickup_frequency=body.pickup_frequency,
            start_date=body.start_date, end_date=body.end_date,
        )
        db.add(p)
        db.flush()
        pickup.sign(db, p, current_user, link.parent_id, name, strokes, code)
        rows.append(p)
    db.commit()
    return _parent_view(rows, current_user, pickup.child_names(db, links))[0]


def _open_batch(db: Session, user: User, batch_id: UUID, wanted: str):
    rows, children = _my_rows(db, user, PickupPass.batch_id == batch_id)
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if any(p.status != wanted for p in rows) or rows[0].end_date < date.today():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This pickup was already answered or has passed.")
    return rows, children


@parent_router.post("/{batch_id}/sign")
async def sign_request(
    batch_id: UUID, body: SignRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """Answer a front-desk request: yes, this person may take my child."""
    rows, children = _open_batch(db, current_user, batch_id, "requested")
    name, strokes = _signature_parts(current_user, body.signature)
    links = {p.id: _signing_parent(db, current_user, p.child_id) for p in rows}
    for p in rows:
        _refuse_blocked_person(db, p.child_id, p.person_name)
    code = pickup.new_code(db)
    for p in rows:
        pickup.sign(db, p, current_user, links[p.id].parent_id, name, strokes, code)
    db.commit()
    return _parent_view(rows, current_user, children)[0]


@parent_router.post("/{batch_id}/decline")
async def decline_request(batch_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows, children = _open_batch(db, current_user, batch_id, "requested")
    for p in rows:
        _signing_parent(db, current_user, p.child_id)
        p.status, p.ended_at = "declined", datetime.utcnow()
        pickup.audit(db, current_user, "pickup_declined", p, "Parent declined the front desk's request")
    db.commit()
    return _parent_view(rows, current_user, children)[0]


@parent_router.post("/{batch_id}/cancel")
async def cancel_pass(batch_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows, children = _open_batch(db, current_user, batch_id, "approved")
    if rows[0].signed_by_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the person who signed can cancel this. Please call the center.")
    for p in rows:
        p.status, p.ended_at = "cancelled", datetime.utcnow()
        pickup.audit(db, current_user, "pickup_cancelled", p, "Cancelled by the parent who signed")
    db.commit()
    return _parent_view(rows, current_user, children)[0]


# ── Front desk ───────────────────────────────────────────────────────────

def _desk_view(db: Session, p: PickupPass) -> dict:
    child = db.get(Child, p.child_id)
    a = db.query(Attendance).filter(
        Attendance.child_id == p.child_id, Attendance.attendance_date == date.today()
    ).first()
    return {
        "id": str(p.id),
        "status": "expired" if p.status == "requested" and p.end_date < date.today() else p.status,
        "child_id": str(p.child_id),
        "child_name": f"{child.first_name} {child.last_name}",
        "attendance_id": str(a.id) if a and not a.check_out_time else None,
        "checked_out": bool(a and a.check_out_time),
        "person_name": p.person_name,
        "person_relationship": p.person_relationship,
        "pickup_frequency": p.pickup_frequency or "occasional",
        "note": p.note,
        "start_date": p.start_date.isoformat(),
        "end_date": p.end_date.isoformat(),
        "signed_by": p.signed_name,
        "signed_at": p.signed_at.isoformat() + "Z" if p.signed_at else None,
        "signature_strokes": p.signature_strokes,
    }


@staff_router.get("/guardians/{child_id}")
async def pickup_guardians(child_id: UUID, db: Session = Depends(get_db)):
    """Names of the guardians who may take this child, for the kiosk's pickup question."""
    from app.models.child import ChildParent
    links = {
        link.parent_id: link.relationship_type
        for link in db.query(ChildParent).filter(ChildParent.child_id == child_id)
    }
    return [
        {"id": str(g.id), "name": f"{g.first_name} {g.last_name}", "relationship": links.get(g.id)}
        for g in pickup.pickup_guardians(db, child_id)
    ]


@staff_router.post("/lookup")
async def lookup_code(body: CodeLookup, db: Session = Depends(get_db)):
    """The person at the door types the code their family gave them."""
    passes = pickup.usable_passes(db, PickupPass.pickup_code == body.code)
    if not passes:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="That code is not valid today. Check it, or ask the parent to sign now.")
    return [_desk_view(db, p) for p in passes]


@staff_router.post("/requests", status_code=status.HTTP_201_CREATED)
async def request_signature(
    body: PickupRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    """
    Ask this child's parents to sign for the person at the door. If one already
    signed for that person today, or was already asked, that pass is returned.
    """
    child = db.get(Child, body.child_id)
    if child is None or not child.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Child not found")
    alert = blocked_guardian_alert(db, child.id, body.person_name)
    if alert:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=alert)

    signers = pickup.signing_guardians(db, child.id)
    today = date.today()
    waiting = db.query(PickupPass).filter(
        PickupPass.child_id == child.id, PickupPass.status == "requested", PickupPass.end_date >= today
    ).all()
    existing = next(
        (p for p in pickup.usable_passes(db, PickupPass.child_id == child.id) + waiting
         if same_name(p.person_name, body.person_name)), None)
    if existing is None:
        existing = PickupPass(
            batch_id=pickup.new_batch_id(), child_id=child.id, status="requested", person_name=body.person_name,
            person_relationship=(body.person_relationship or "").strip() or None,
            pickup_frequency="occasional",
            start_date=today, end_date=today, requested_by=current_user.id,
        )
        db.add(existing)
        db.commit()
        push.pickup_request(db, child, [g.user_id for g in signers], existing.id)
        for g in signers:
            if g.email:
                send_email(db, g.email, "pickup_request", {
                    "parent_first_name": g.first_name, "child_first_name": child.first_name,
                    "person_name": existing.person_name,
                    "portal_link": (settings.FRONTEND_URL or "").rstrip("/") + "/parent",
                    "center_name": settings.DAYCARE_NAME, "center_phone": settings.DAYCARE_PHONE,
                })
    return {**_desk_view(db, existing), "parents_asked": [f"{g.first_name} {g.last_name}" for g in signers]}


@staff_router.get("/child/{child_id}")
async def child_passes(child_id: UUID, db: Session = Depends(get_db)):
    """The signed record for a child's file: who signed, for whom, and each release."""
    rows = db.query(PickupPass).filter(PickupPass.child_id == child_id).order_by(PickupPass.created_at.desc()).limit(200).all()
    releases = db.query(Attendance).filter(
        Attendance.child_id == child_id,
        Attendance.pickup_pass_id.isnot(None) | Attendance.pickup_override_reason.isnot(None),
    ).order_by(Attendance.attendance_date.desc()).limit(200).all()
    return {
        "passes": [_desk_view(db, p) for p in rows],
        "releases": [{
            "date": a.attendance_date.isoformat(),
            "time": a.check_out_time.strftime("%H:%M") if a.check_out_time else None,
            "person_name": a.check_out_by_name,
            "id_check": a.pickup_id_check,
            "left_by": a.pickup_left_by,
            "pass_id": str(a.pickup_pass_id) if a.pickup_pass_id else None,
            "paper_note": a.pickup_override_reason,
        } for a in releases],
    }


@staff_router.get("/{pass_id}")
async def get_pass(pass_id: UUID, db: Session = Depends(get_db)):
    """The kiosk checks this every few seconds while it waits for a signature."""
    p = db.get(PickupPass, pass_id)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return _desk_view(db, p)


@staff_router.post("/{pass_id}/cancel")
async def center_cancels(pass_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    p = db.get(PickupPass, pass_id)
    if p is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if p.status in ("approved", "requested"):
        p.status, p.ended_at = "cancelled", datetime.utcnow()
        pickup.audit(db, current_user, "pickup_cancelled", p, "Cancelled by the center")
        db.commit()
    return _desk_view(db, p)
