# Public Endpoints (no login): enrollment inquiry form (issue #43, PR 2)
# ============================================
# The only unauthenticated write in the API besides login/register. Guarded by:
#   - a honeypot field bots fill in (silently accepted, nothing saved),
#   - a per-IP limit of 5 inquiries an hour, and the global rate limiter,
#   - strict field validation and size caps in the schema,
#   - CSRF origin checks from the middleware (the form is served from our app).
# Responses never echo stored data or reveal whether a family already exists.

import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.models.enrollment_crm import AgeGroup
from app.schemas.enrollment_crm import PublicCenterInfo, PublicInquiryCreate, PublicInquiryResponse
from app.services import lead_service

router = APIRouter()

THANK_YOU = "Thank you! We received your inquiry and will be in touch within two business days."


class InquiryLimiter:
    """In-memory sliding window per client IP. Swap for Redis with multiple workers."""
    max_per_window = 5
    window_seconds = 3600
    _hits: dict = defaultdict(deque)

    @classmethod
    def reset(cls) -> None:
        cls._hits.clear()

    @classmethod
    def allow(cls, key: str) -> bool:
        now = time.monotonic()
        hits = cls._hits[key]
        while hits and now - hits[0] > cls.window_seconds:
            hits.popleft()
        if len(hits) >= cls.max_per_window:
            return False
        hits.append(now)
        return True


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
    client_ip = request.client.host if request.client else "unknown"
    if not InquiryLimiter.allow(client_ip):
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
