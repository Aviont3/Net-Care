# Parent billing (#40): a family's own invoices, payments and online pay
# ============================================
# Mounted at /parent/billing with the parent-only dependency. A parent sees
# only invoices billed to their own Parent record (resolved by
# Parent.user_id, same as the rest of the portal).

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.api.v1.endpoints.billing import invoice_response, payment_response
from app.api.v1.endpoints.parent_portal import _get_parent_records
from app.core.security import get_current_user
from app.database import get_db
from app.models.billing import Invoice, Payment
from app.models.user import User
from app.schemas.billing import CheckoutResponse, InvoiceResponse, ParentBillingConfig, PaymentResponse
from app.services import stripe_payments
from app.services.billing import BillingError

router = APIRouter()


def _parent_ids(db: Session, user: User) -> list:
    if user.role != "parent":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Parent access only")
    parents = _get_parent_records(db, user)
    if not parents:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No parent profile found for this account")
    return [p.id for p in parents]


def _own_invoice(db: Session, user: User, invoice_id: UUID) -> Invoice:
    invoice = (
        db.query(Invoice)
        .options(
            selectinload(Invoice.line_items),
            selectinload(Invoice.payments),
            selectinload(Invoice.parent),
        )
        .filter(Invoice.id == invoice_id, Invoice.parent_id.in_(_parent_ids(db, user)), Invoice.status != "void")
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return invoice


@router.get("/config", response_model=ParentBillingConfig)
async def billing_config(current_user: User = Depends(get_current_user)):
    """Whether the Pay online button should show."""
    configured = stripe_payments.is_configured()
    return {"online_payments": configured, "payment_methods": stripe_payments.payment_method_types() if configured else []}


@router.get("/invoices", response_model=List[InvoiceResponse])
async def my_invoices(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The family's invoices, newest first. Void invoices are hidden."""
    rows = (
        db.query(Invoice)
        .options(
            selectinload(Invoice.line_items),
            selectinload(Invoice.payments),
            selectinload(Invoice.parent),
        )
        .filter(Invoice.parent_id.in_(_parent_ids(db, current_user)), Invoice.status != "void")
        .order_by(Invoice.period_start.desc(), Invoice.invoice_number.desc())
        .limit(60)
        .all()
    )
    return [invoice_response(i) for i in rows]


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def my_invoice(invoice_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return invoice_response(_own_invoice(db, current_user, invoice_id))


@router.get("/payments", response_model=List[PaymentResponse])
async def my_payments(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Payment history: every payment except ones staff voided."""
    rows = (
        db.query(Payment)
        .options(selectinload(Payment.parent), selectinload(Payment.invoice))
        .filter(Payment.parent_id.in_(_parent_ids(db, current_user)), Payment.status != "void")
        .order_by(Payment.paid_on.desc(), Payment.created_at.desc())
        .limit(200)
        .all()
    )
    return [payment_response(p) for p in rows]


@router.post("/invoices/{invoice_id}/checkout", response_model=CheckoutResponse)
async def start_checkout(invoice_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """A Stripe Checkout link to pay the invoice's balance by card or bank account."""
    invoice = _own_invoice(db, current_user, invoice_id)
    if not stripe_payments.is_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Online payments aren't set up yet. Please pay the center directly.")
    if any(p.status == "pending" for p in invoice.payments):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A bank payment for this invoice is still processing")
    try:
        session = stripe_payments.create_checkout_session(invoice, invoice.parent.email if invoice.parent else current_user.email)
    except BillingError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Couldn't reach the payment provider. Please try again.")
    return {"url": session["url"], "amount": session["amount"]}
