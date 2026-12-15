# Email Template Endpoints (enrollment CRM, issue #43)
# ============================================
# Admins edit the wording of the automatic pipeline emails, preview them with
# sample data, and send a test to themselves.

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.enrollment_crm import EmailTemplate
from app.models.user import User
from app.schemas.enrollment_crm import (
    EmailPreviewResponse,
    EmailTemplateResponse,
    EmailTemplateUpdate,
    EmailTestRequest,
    EmailTestResponse,
)
from app.services.email_service import (
    EMAIL_TEMPLATE_DEFAULTS,
    ensure_default_templates,
    render_template,
    send_email,
    unknown_placeholders,
)

router = APIRouter()

SAMPLE_CONTEXT = {
    "parent_first_name": "Jordan",
    "child_first_name": "Maya",
    "age_group": "Toddler",
    "status_link": "https://example.com/waitlist/status/sample",
    "tour_time": "Tuesday at 10:00 AM",
    "offer_expires": "Friday",
    "start_date": "Monday, January 5",
    "invoice_number": "INV-202601-0001",
    "billing_period": "Jan 1 to Jan 31, 2026",
    "amount_due": "$850.00",
    "due_date": "January 8, 2026",
    "billing_link": "https://example.com/parent?tab=billing",
    "amount_paid": "$850.00",
    "payment_method": "card",
    "paid_on": "January 6, 2026",
    "balance_remaining": "$0.00",
}


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can manage email templates")


def _to_response(t: EmailTemplate) -> EmailTemplateResponse:
    r = EmailTemplateResponse.model_validate(t)
    r.placeholders = EMAIL_TEMPLATE_DEFAULTS.get(t.key, {}).get("placeholders", [])
    return r


def _get_or_404(db: Session, key: str) -> EmailTemplate:
    if key not in EMAIL_TEMPLATE_DEFAULTS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")
    ensure_default_templates(db)
    return db.query(EmailTemplate).filter(EmailTemplate.key == key).first()


@router.get("/", response_model=List[EmailTemplateResponse])
async def list_templates(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    ensure_default_templates(db)
    order = list(EMAIL_TEMPLATE_DEFAULTS)
    rows = db.query(EmailTemplate).filter(EmailTemplate.key.in_(order)).all()
    return [_to_response(t) for t in sorted(rows, key=lambda t: order.index(t.key))]


@router.put("/{key}", response_model=EmailTemplateResponse)
async def update_template(
    key: str,
    data: EmailTemplateUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    tpl = _get_or_404(db, key)
    changes = data.model_dump(exclude_unset=True)
    bad = unknown_placeholders(changes.get("subject", "") + changes.get("body", ""), key)
    if bad:
        raise HTTPException(status_code=422, detail=f"Unknown placeholders: {', '.join(bad)}")
    for field, value in changes.items():
        setattr(tpl, field, value)
    db.commit()
    db.refresh(tpl)
    return _to_response(tpl)


@router.post("/{key}/reset", response_model=EmailTemplateResponse)
async def reset_template(key: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Restore the default wording."""
    _require_admin(current_user)
    tpl = _get_or_404(db, key)
    d = EMAIL_TEMPLATE_DEFAULTS[key]
    tpl.subject, tpl.body, tpl.is_active = d["subject"], d["body"], True
    db.commit()
    db.refresh(tpl)
    return _to_response(tpl)


@router.get("/{key}/preview", response_model=EmailPreviewResponse)
async def preview_template(key: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_admin(current_user)
    tpl = _get_or_404(db, key)
    if not tpl.is_active:
        raise HTTPException(status_code=409, detail="Template is turned off")
    email = render_template(db, key, SAMPLE_CONTEXT)
    return EmailPreviewResponse(subject=email.subject, body=email.body)


@router.post("/{key}/test", response_model=EmailTestResponse)
async def send_test(
    key: str,
    data: EmailTestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Send the template with sample data. Only to the admin's own address, so it can't be used to spam."""
    _require_admin(current_user)
    _get_or_404(db, key)
    if data.to_email.lower() != (current_user.email or "").lower():
        raise HTTPException(status_code=400, detail="Test emails can only be sent to your own address")
    result = send_email(db, data.to_email, key, SAMPLE_CONTEXT)
    return EmailTestResponse(status=result.status, error=result.error)
