# Lead Pipeline Endpoints (enrollment CRM, issue #43, PR 2)
# ============================================
# Staff work the pipeline here: list and filter families, move them between
# stages, add notes, book tours and record how they went. Every change is
# logged on the lead's timeline. Staff-only via the router dependency.

import json
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.core.security import get_current_user
from app.database import get_db
from app.models.enrollment_crm import AgeGroup, LEAD_STAGES, Lead, LeadChild, WaitlistOffer
from app.models.user import User
from app.schemas.enrollment_crm import (
    LeadChildResponse,
    LeadChildUpdate,
    LeadCreate,
    LeadDetailResponse,
    LeadEventResponse,
    LeadResponse,
    LeadUpdate,
    NoteCreate,
    OfferResponse,
    StageChange,
    TourOutcome,
    TourReminderRun,
    TourSchedule,
)
from app.services import lead_service
from app.services.lead_service import PipelineError

router = APIRouter()


def _child_out(c: LeadChild) -> LeadChildResponse:
    return LeadChildResponse(
        id=c.id, first_name=c.first_name, last_name=c.last_name, birth_date=c.birth_date,
        due_date=c.due_date, desired_start_date=c.desired_start_date,
        days_needed=[d for d in (c.days_needed or "").split(",") if d],
        age_group_id=c.age_group_id, age_group_name=c.age_group.name if c.age_group else None,
        converted_child_id=c.converted_child_id,
    )


def _lead_fields(lead: Lead) -> dict:
    return dict(
        id=lead.id, parent_first_name=lead.parent_first_name, parent_last_name=lead.parent_last_name,
        email=lead.email, phone=lead.phone, preferred_contact=lead.preferred_contact, source=lead.source,
        heard_about=lead.heard_about, message=lead.message, notes=lead.notes, stage=lead.stage,
        stage_changed_at=lead.stage_changed_at,
        days_in_stage=max((datetime.utcnow() - lead.stage_changed_at).days, 0),
        priority_tier=lead.priority_tier, waitlist_added_at=lead.waitlist_added_at,
        lost_reason=lead.lost_reason, tour_at=lead.tour_at, tour_outcome=lead.tour_outcome,
        assigned_to=lead.assigned_to, created_at=lead.created_at,
        children=[_child_out(c) for c in lead.children],
    )


def _lead_out(lead: Lead) -> LeadResponse:
    return LeadResponse(**_lead_fields(lead))


def offer_out(o: WaitlistOffer) -> OfferResponse:
    return OfferResponse(
        id=o.id, lead_id=o.lead_id, lead_child_id=o.lead_child_id, child_first_name=o.child.first_name,
        parent_name=f"{o.lead.parent_first_name} {o.lead.parent_last_name}",
        age_group_id=o.age_group_id, age_group_name=o.age_group.name, start_date=o.start_date,
        expires_at=o.expires_at, status=o.status, responded_at=o.responded_at,
        response_note=o.response_note, note=o.note, created_at=o.created_at,
        made_by_name=f"{o.maker.first_name} {o.maker.last_name}" if o.maker else None,
    )


def _detail_out(lead: Lead) -> LeadDetailResponse:
    events = [
        LeadEventResponse(
            id=e.id, type=e.type, detail=e.detail, created_at=e.created_at,
            actor_name=f"{e.actor.first_name} {e.actor.last_name}" if e.actor else None,
        )
        for e in sorted(lead.events, key=lambda e: e.created_at, reverse=True)
    ]
    offers = [offer_out(o) for o in sorted(lead.offers, key=lambda o: o.created_at, reverse=True)]
    return LeadDetailResponse(**_lead_fields(lead), events=events, offers=offers,
                              status_link=lead_service.status_link(lead))


def _get_or_404(db: Session, lead_id: UUID) -> Lead:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Family not found")
    return lead


def _pipeline(fn):
    try:
        return fn()
    except PipelineError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/", response_model=List[LeadResponse])
async def list_leads(
    stage: Optional[str] = None,
    age_group_id: Optional[UUID] = None,
    q: Optional[str] = Query(None, max_length=100),
    include_closed: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Families in the pipeline, newest first. Enrolled and lost are hidden unless asked for."""
    query = db.query(Lead).options(selectinload(Lead.children).selectinload(LeadChild.age_group))
    if stage:
        if stage not in LEAD_STAGES:
            raise HTTPException(status_code=422, detail="Unknown stage")
        query = query.filter(Lead.stage == stage)
    elif not include_closed:
        query = query.filter(Lead.stage.notin_(("enrolled", "lost")))
    if age_group_id:
        query = query.filter(Lead.children.any(LeadChild.age_group_id == age_group_id))
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.filter(or_(
            Lead.parent_first_name.ilike(like), Lead.parent_last_name.ilike(like),
            Lead.email.ilike(like), Lead.phone.ilike(like),
            Lead.children.any(LeadChild.first_name.ilike(like)),
        ))
    return [_lead_out(lead) for lead in query.order_by(Lead.created_at.desc()).limit(500).all()]


@router.post("/", response_model=LeadDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_lead(data: LeadCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Add a family by hand (phone call, walk-in, referral)."""
    lead = lead_service.create_lead(
        db, data, source=data.source, actor=current_user, priority_tier=data.priority_tier, notes=data.notes
    )
    if data.send_email:
        lead_service.send_lead_email(db, lead, "inquiry_received")
    return _detail_out(lead)


@router.post("/tour-reminders/run", response_model=TourReminderRun)
async def run_tour_reminders(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Send reminders for tours 12 to 36 hours away. Admin only; the daily job also runs it."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can run reminders")
    return TourReminderRun(sent=lead_service.send_due_tour_reminders(db))


@router.get("/{lead_id}", response_model=LeadDetailResponse)
async def get_lead(lead_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return _detail_out(_get_or_404(db, lead_id))


@router.patch("/{lead_id}", response_model=LeadDetailResponse)
async def update_lead(
    lead_id: UUID, data: LeadUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    lead = _get_or_404(db, lead_id)
    changes = data.model_dump(exclude_unset=True)
    reason = changes.pop("priority_reason", None)
    if "priority_tier" in changes:
        tier = changes.pop("priority_tier")
        if tier != lead.priority_tier and not (reason or "").strip():
            raise HTTPException(status_code=422, detail="Give a reason for changing priority")
        lead_service.update_priority(db, lead, tier, current_user, reason)
    if "assigned_to" in changes and changes["assigned_to"] is not None:
        if not db.query(User).filter(User.id == changes["assigned_to"], User.role.in_(("admin", "staff"))).first():
            raise HTTPException(status_code=422, detail="Assign to a staff member")
    if "email" in changes and changes["email"]:
        changes["email"] = str(changes["email"]).lower()
    edited = sorted(k for k, v in changes.items() if getattr(lead, k) != v)
    for field, value in changes.items():
        setattr(lead, field, value)
    if edited:
        lead_service.log_event(db, lead, "edited", current_user, fields=edited)
    db.commit()
    db.refresh(lead)
    return _detail_out(lead)


@router.patch("/{lead_id}/children/{child_id}", response_model=LeadDetailResponse)
async def update_lead_child(
    lead_id: UUID, child_id: UUID, data: LeadChildUpdate,
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
):
    lead = _get_or_404(db, lead_id)
    child = next((c for c in lead.children if c.id == child_id), None)
    if not child:
        raise HTTPException(status_code=404, detail="Child not found on this family")
    changes = data.model_dump(exclude_unset=True)
    manual_group = "age_group_id" in changes
    if manual_group and changes["age_group_id"] is not None:
        if not db.query(AgeGroup).filter(AgeGroup.id == changes["age_group_id"]).first():
            raise HTTPException(status_code=422, detail="Unknown age group")
    if "days_needed" in changes:
        changes["days_needed"] = ",".join(changes["days_needed"] or []) or None
    for field, value in changes.items():
        setattr(child, field, value)
    if not child.birth_date and not child.due_date:
        raise HTTPException(status_code=422, detail="Give a birth date or due date")
    if not manual_group and {"birth_date", "due_date", "desired_start_date"} & changes.keys():
        group = lead_service.match_age_group(db, child)
        child.age_group_id = group.id if group else None
    lead_service.log_event(db, lead, "child_edited", current_user, child=child.first_name, fields=sorted(changes))
    db.commit()
    db.refresh(lead)
    return _detail_out(lead)


@router.post("/{lead_id}/stage", response_model=LeadDetailResponse)
async def change_stage(
    lead_id: UUID, data: StageChange, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    lead = _get_or_404(db, lead_id)
    return _detail_out(_pipeline(lambda: lead_service.change_stage(db, lead, data.stage, current_user, data.lost_reason)))


@router.post("/{lead_id}/notes", response_model=LeadDetailResponse, status_code=status.HTTP_201_CREATED)
async def add_note(
    lead_id: UUID, data: NoteCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    lead = _get_or_404(db, lead_id)
    lead_service.log_event(db, lead, "note", current_user, text=data.text.strip())
    db.commit()
    db.refresh(lead)
    return _detail_out(lead)


@router.post("/{lead_id}/tour", response_model=LeadDetailResponse)
async def schedule_tour(
    lead_id: UUID, data: TourSchedule, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    lead = _get_or_404(db, lead_id)
    return _detail_out(_pipeline(lambda: lead_service.schedule_tour(db, lead, data.tour_at, current_user)))


@router.post("/{lead_id}/tour/outcome", response_model=LeadDetailResponse)
async def tour_outcome(
    lead_id: UUID, data: TourOutcome, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    lead = _get_or_404(db, lead_id)
    return _detail_out(_pipeline(lambda: lead_service.record_tour_outcome(db, lead, data.outcome, data.note, current_user)))
