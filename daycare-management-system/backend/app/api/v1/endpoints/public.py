# Public Endpoints (no login): enrollment inquiry form (issue #43, PR 2),
# the parent's waitlist status page (PR 3), and Net Care trial requests
# ============================================
# The inquiry form is guarded by:
#   - a honeypot field bots fill in (silently accepted, nothing saved),
#   - a per-IP limit of 5 inquiries an hour, and the global rate limiter,
#   - strict field validation and size caps in the schema,
#   - CSRF origin checks from the middleware (the form is served from our app).
# Responses never echo stored data or reveal whether a family already exists.
#
# The status page is reached by the 256-bit secret in the family's emails
# (/waitlist/status/{token}). It shows first names, place in line and any
# open offer, and lets the parent accept or decline, confirm interest or
# leave. Unknown tokens get a plain 404; lookups are rate limited per IP.

import logging
import time
from collections import defaultdict, deque
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.client_ip import client_ip
from app.core.config import settings
from app.database import get_db
from app.models.enrollment_crm import AgeGroup, Lead
from app.schemas.enrollment_crm import (
    PublicCenterInfo,
    PublicInquiryCreate,
    PublicInquiryResponse,
    StatusChild,
    StatusOffer,
    StatusOfferAnswer,
    StatusWithdraw,
    WaitlistStatus,
)
from app.services import lead_service, waitlist_service
from app.services.lead_service import PipelineError

router = APIRouter()
logger = logging.getLogger(__name__)

THANK_YOU = "Thank you! We received your inquiry and will be in touch within two business days."
TRIAL_THANK_YOU = "Thank you! We received your request and will be in touch within two business days to start your trial."


class SlidingWindowLimiter:
    """In-memory sliding window per client IP. Swap for Redis with multiple workers."""

    def __init__(self, max_per_window: int, window_seconds: int):
        self.max_per_window = max_per_window
        self.window_seconds = window_seconds
        self._hits: dict = defaultdict(deque)

    def reset(self) -> None:
        self._hits.clear()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > self.window_seconds:
            hits.popleft()
        if len(hits) >= self.max_per_window:
            return False
        hits.append(now)
        return True


InquiryLimiter = SlidingWindowLimiter(max_per_window=5, window_seconds=3600)
TrialRequestLimiter = SlidingWindowLimiter(max_per_window=5, window_seconds=3600)
StatusLimiter = SlidingWindowLimiter(max_per_window=60, window_seconds=600)


class TrialRequestCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    program_name: str = Field(..., min_length=1, max_length=150)
    plan: Literal["home", "center", "multisite"]
    phone: Optional[str] = Field(None, max_length=20)
    message: Optional[str] = Field(None, max_length=2000)
    website: Optional[str] = None  # honeypot


@router.get("/center", response_model=PublicCenterInfo)
async def center_info(db: Session = Depends(get_db)):
    """Name, phone and age groups shown at the top of the inquiry form."""
    groups = (
        db.query(AgeGroup.name)
        .filter(AgeGroup.is_active == True)  # noqa: E712
        .order_by(AgeGroup.sort_order, AgeGroup.min_age_months)
        .all()
    )
    return PublicCenterInfo(
        center_name=settings.DAYCARE_NAME, center_phone=settings.DAYCARE_PHONE, age_groups=[g for (g,) in groups]
    )


@router.post("/inquiries", response_model=PublicInquiryResponse, status_code=status.HTTP_201_CREATED)
async def submit_inquiry(data: PublicInquiryCreate, request: Request, db: Session = Depends(get_db)):
    if not InquiryLimiter.allow(client_ip(request)):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="Too many inquiries from this connection. Please call us instead.")
    if data.website:  # honeypot tripped: look successful, save nothing
        return PublicInquiryResponse(message=THANK_YOU)

    priority = "sibling" if data.has_enrolled_sibling else "standard"
    lead = lead_service.create_lead(db, data, source="website", priority_tier=priority)
    if data.has_enrolled_sibling:
        lead_service.log_event(db, lead, "note", None, text="Parent says a sibling is enrolled; please confirm.")
        db.commit()
    lead_service.send_lead_email(db, lead, "inquiry_received")
    return PublicInquiryResponse(message=THANK_YOU)


@router.post("/trial-requests", response_model=PublicInquiryResponse, status_code=status.HTTP_201_CREATED)
async def submit_trial_request(data: TrialRequestCreate, request: Request):
    """Provider trial / contact request from the public pricing page. No login."""
    if not TrialRequestLimiter.allow(client_ip(request)):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="Too many requests from this connection. Please try again later.")
    if data.website:
        return PublicInquiryResponse(message=TRIAL_THANK_YOU)
    logger.info(
        "Trial request plan=%s program=%s email=%s",
        data.plan, data.program_name, data.email,
    )
    return PublicInquiryResponse(message=TRIAL_THANK_YOU)


# ── Parent waitlist status page (PR 3) ────────────────────────

PARENT_STAGE_LABELS = {
    "inquiry": "Inquiry received",
    "tour": "Tour",
    "applied": "Application received",
    "waitlisted": "On the waitlist",
    "offered": "Spot offered",
    "enrolled": "Enrolled",
    "lost": "No longer on our list",
}


def _lead_by_token(db: Session, token: str, request: Request) -> Lead:
    if not StatusLimiter.allow(client_ip(request)):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail="Too many requests. Please try again in a few minutes.")
    lead = db.query(Lead).filter(Lead.status_token == token).first() if 20 <= len(token) <= 64 else None
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This link isn't valid. Please contact us.")
    return lead


def _status_out(db: Session, lead: Lead) -> WaitlistStatus:
    children = []
    ranked = waitlist_service.ranked_waitlist(db) if lead.stage == "waitlisted" else {}
    for c in lead.children:
        pos = waitlist_service.position_in(ranked, c) if lead.stage == "waitlisted" else None
        children.append(StatusChild(
            first_name=c.first_name, age_group_name=c.age_group.name if c.age_group else None,
            position=pos[0] if pos else None, waitlist_size=pos[1] if pos else None,
        ))
    offer = waitlist_service.holding_offer_for(lead)
    offer_out = None
    if offer:
        offer_out = StatusOffer(
            child_first_name=offer.child.first_name, age_group_name=offer.age_group.name,
            start_date=offer.start_date, expires_at=offer.expires_at,
            expires_label=lead_service.format_local(offer.expires_at), status=offer.status,
        )
    return WaitlistStatus(
        center_name=settings.DAYCARE_NAME, center_phone=settings.DAYCARE_PHONE,
        parent_first_name=lead.parent_first_name, stage=lead.stage,
        stage_label=PARENT_STAGE_LABELS.get(lead.stage, lead.stage), children=children, offer=offer_out,
        interest_confirmed_at=lead.interest_confirmed_at, can_confirm=lead.stage == "waitlisted",
        can_withdraw=lead.stage not in ("enrolled", "lost"),
    )


def _act(fn):
    try:
        fn()
    except PipelineError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("/waitlist-status/{token}", response_model=WaitlistStatus)
async def waitlist_status(token: str, request: Request, db: Session = Depends(get_db)):
    lead = _lead_by_token(db, token, request)
    offer = waitlist_service.open_offer_for(lead)
    if offer and offer.expires_at < lead_service.now():  # don't wait for the daily job
        waitlist_service.expire(db, offer, lead_service.now())
        db.refresh(lead)
    return _status_out(db, lead)


@router.post("/waitlist-status/{token}/offer", response_model=WaitlistStatus)
async def answer_offer(token: str, data: StatusOfferAnswer, request: Request, db: Session = Depends(get_db)):
    lead = _lead_by_token(db, token, request)
    offer = waitlist_service.open_offer_for(lead)
    if not offer:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="There is no open offer to answer")
    _act(lambda: waitlist_service.respond(db, offer, data.action, keep_on_waitlist=data.keep_on_waitlist))
    db.refresh(lead)
    return _status_out(db, lead)


@router.post("/waitlist-status/{token}/confirm", response_model=WaitlistStatus)
async def confirm_interest(token: str, request: Request, db: Session = Depends(get_db)):
    lead = _lead_by_token(db, token, request)
    _act(lambda: waitlist_service.confirm_interest(db, lead))
    db.refresh(lead)
    return _status_out(db, lead)


@router.post("/waitlist-status/{token}/withdraw", response_model=WaitlistStatus)
async def withdraw(token: str, data: StatusWithdraw, request: Request, db: Session = Depends(get_db)):
    lead = _lead_by_token(db, token, request)
    _act(lambda: waitlist_service.parent_withdraw(db, lead, data.reason))
    db.refresh(lead)
    return _status_out(db, lead)
