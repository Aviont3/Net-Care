# Waitlist and Spot Offers (enrollment CRM, issue #43, PR 3)
# ============================================
# The ranked waitlist per age group with open spots, and spot offers.
# Staff can view and record a family's answer taken by phone; only admins
# make or withdraw offers and run the daily job by hand. Staff-only via the
# router dependency. Rules live in app/services/waitlist_service.py.

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.enrollment_crm import HOLDING_OFFER_STATUSES, OFFER_STATUSES, Lead, WaitlistOffer
from app.models.user import User
from app.schemas.enrollment_crm import (
    DailyJobRun,
    OfferCreate,
    OfferRespond,
    OfferResponse,
    OfferWithdraw,
    WaitlistEntryResponse,
    WaitlistGroupResponse,
)
from app.services import waitlist_service
from app.services.lead_service import PipelineError
from app.api.v1.endpoints.leads import offer_out

router = APIRouter()


def _require_admin(user: User, action: str) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Only admins can {action}")


def _pipeline(fn):
    try:
        return fn()
    except PipelineError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


def _entry_out(e: waitlist_service.WaitlistEntry) -> WaitlistEntryResponse:
    lead, child = e.lead, e.child
    return WaitlistEntryResponse(
        position=e.position, lead_id=lead.id, lead_child_id=child.id, child_first_name=child.first_name,
        child_last_name=child.last_name, birth_date=child.birth_date, due_date=child.due_date,
        desired_start_date=child.desired_start_date,
        days_needed=[d for d in (child.days_needed or "").split(",") if d],
        parent_name=f"{lead.parent_first_name} {lead.parent_last_name}", email=lead.email, phone=lead.phone,
        priority_tier=lead.priority_tier, waitlist_added_at=lead.waitlist_added_at,
        last_checkin_sent_at=lead.last_checkin_sent_at, interest_confirmed_at=lead.interest_confirmed_at,
    )


def _offer_or_404(db: Session, offer_id: UUID) -> WaitlistOffer:
    offer = db.query(WaitlistOffer).filter(WaitlistOffer.id == offer_id).first()
    if not offer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found")
    return offer


@router.get("/", response_model=List[WaitlistGroupResponse])
async def get_waitlist(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Every active age group with today's capacity and its ranked waitlist.
    Children who match no age group are listed last so they aren't forgotten."""
    ranked = waitlist_service.ranked_waitlist(db)
    result = []
    for row in waitlist_service.capacity(db):
        bucket = ranked.get(row.group.id)
        result.append(WaitlistGroupResponse(
            age_group_id=row.group.id, age_group_name=row.group.name,
            licensed_capacity=row.group.licensed_capacity, enrolled_count=row.enrolled,
            held_spots=row.held, open_spots=row.open_spots,
            entries=[_entry_out(e) for e in (bucket.entries if bucket else [])],
        ))
    active_ids = {r.age_group_id for r in result}
    leftovers = [e for gid, b in ranked.items() if gid not in active_ids for e in b.entries]
    if leftovers:
        result.append(WaitlistGroupResponse(
            age_group_name="No age group",
            entries=[_entry_out(waitlist_service.WaitlistEntry(e.lead, e.child, i + 1))
                     for i, e in enumerate(leftovers)],
        ))
    return result


@router.get("/offers", response_model=List[OfferResponse])
async def list_offers(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Offers that hold a spot (open or accepted) by default, soonest deadline first."""
    query = db.query(WaitlistOffer)
    if status_filter:
        if status_filter not in OFFER_STATUSES:
            raise HTTPException(status_code=422, detail="Unknown offer status")
        query = query.filter(WaitlistOffer.status == status_filter)
    else:
        query = query.filter(WaitlistOffer.status.in_(HOLDING_OFFER_STATUSES))
    return [offer_out(o) for o in query.order_by(WaitlistOffer.expires_at).limit(500).all()]


@router.post("/offers", response_model=OfferResponse, status_code=status.HTTP_201_CREATED)
async def make_offer(data: OfferCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_admin(current_user, "offer spots")
    lead = db.query(Lead).filter(Lead.id == data.lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Family not found")
    offer = _pipeline(lambda: waitlist_service.make_offer(
        db, lead, child_id=data.lead_child_id, start_date=data.start_date, respond_days=data.respond_days,
        actor=current_user, note=data.note, skip_reason=data.skip_reason,
    ))
    return offer_out(offer)


@router.post("/offers/{offer_id}/respond", response_model=OfferResponse)
async def record_response(
    offer_id: UUID, data: OfferRespond, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """Record a family's answer given by phone or in person."""
    offer = _offer_or_404(db, offer_id)
    return offer_out(_pipeline(lambda: waitlist_service.respond(
        db, offer, data.action, actor=current_user, keep_on_waitlist=data.keep_on_waitlist, note=data.note,
    )))


@router.post("/offers/{offer_id}/withdraw", response_model=OfferResponse)
async def withdraw_offer(
    offer_id: UUID, data: OfferWithdraw, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    _require_admin(current_user, "withdraw offers")
    offer = _offer_or_404(db, offer_id)
    return offer_out(_pipeline(lambda: waitlist_service.withdraw(db, offer, current_user, data.reason)))


@router.post("/run-daily", response_model=DailyJobRun)
async def run_daily(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Run the daily job now: expire offers, send reminders and monthly check-ins."""
    _require_admin(current_user, "run the daily job")
    return DailyJobRun(**waitlist_service.run_daily(db))
