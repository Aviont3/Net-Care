# Parent Billing (read-only)
# ============================================
# A parent sees the invoices billed to them, what they've paid, and what's
# left. Nothing here takes a payment, changes an invoice or shows another
# family's records. Internal notes and who recorded a payment stay hidden.

from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.core.security import get_current_user
from app.database import get_db
from app.models.billing import Invoice, Payment
from app.models.child import Parent
from app.models.user import User
from app.schemas.billing import (
    ParentBillingOverview,
    ParentInvoice,
    ParentInvoiceLine,
    ParentPayment,
    ReceiptResponse,
)
from app.services.billing import balance_due, money

router = APIRouter()


def _my_parent_ids(db: Session, current_user: User) -> List[UUID]:
    """
    The Parent records this account may see billing for.

    Ownership is the account link (Parent.user_id). Parent.email isn't unique,
    so an email match is used only for older accounts with no link, and only
    when exactly one unlinked Parent record has that email.
    """
    if current_user.role != "parent":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Parent access only")
    linked = db.query(Parent).filter(Parent.user_id == current_user.id).all()
    if linked:
        return [p.id for p in linked]
    if current_user.email:
        legacy = (
            db.query(Parent)
            .filter(Parent.email == current_user.email, Parent.user_id.is_(None))
            .all()
        )
        if len(legacy) == 1:
            return [legacy[0].id]
    return []


def _visible_payments(invoice: Invoice) -> List[Payment]:
    return sorted(
        (p for p in invoice.payments if not p.is_void),
        key=lambda p: (p.paid_on, p.receipt_number),
        reverse=True,
    )


def _invoice_view(invoice: Invoice) -> ParentInvoice:
    lines = sorted(invoice.line_items, key=lambda li: (li.sort_order or 0, li.service_date or date.min))
    return ParentInvoice(
        id=invoice.id,
        invoice_number=invoice.invoice_number,
        period_start=invoice.period_start,
        period_end=invoice.period_end,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        status=invoice.status,
        total=money(invoice.total),
        amount_paid=money(invoice.amount_paid or 0),
        balance_due=balance_due(invoice),
        line_items=[
            ParentInvoiceLine(
                item_type=li.item_type,
                description=li.description,
                service_date=li.service_date,
                amount=money(li.amount),
            )
            for li in lines
        ],
        payments=[
            ParentPayment(
                id=p.id,
                receipt_number=p.receipt_number,
                amount=money(p.amount),
                method=p.method,
                paid_on=p.paid_on,
                reference=p.reference,
            )
            for p in _visible_payments(invoice)
        ],
    )


@router.get("", response_model=ParentBillingOverview)
async def my_billing(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The signed-in parent's invoices (newest first), payments and balance."""
    parent_ids = _my_parent_ids(db, current_user)
    invoices: List[Invoice] = []
    if parent_ids:
        invoices = (
            db.query(Invoice)
            .options(selectinload(Invoice.line_items), selectinload(Invoice.payments))
            .filter(Invoice.parent_id.in_(parent_ids), Invoice.status != "void")
            .order_by(Invoice.period_start.desc(), Invoice.invoice_number.desc())
            .all()
        )

    open_invoices = [inv for inv in invoices if inv.status == "open" and balance_due(inv) > 0]
    today = date.today()
    next_due: Optional[date] = min((inv.due_date for inv in open_invoices), default=None)
    return ParentBillingOverview(
        balance_due=money(sum((balance_due(inv) for inv in open_invoices), money(0))),
        open_invoice_count=len(open_invoices),
        next_due_date=next_due,
        overdue=any(inv.due_date < today for inv in open_invoices),
        invoices=[_invoice_view(inv) for inv in invoices],
    )


@router.get("/payments/{payment_id}/receipt", response_model=ReceiptResponse)
async def my_receipt(
    payment_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """A receipt for one of the parent's own payments."""
    parent_ids = _my_parent_ids(db, current_user)
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    # Same answer for "doesn't exist" and "not yours", so ids can't be probed.
    if not payment or payment.is_void or payment.parent_id not in parent_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    invoice = payment.invoice
    if invoice is None or invoice.parent_id not in parent_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Receipt not found")
    parent = payment.parent
    return ReceiptResponse(
        receipt_number=payment.receipt_number,
        family_name=f"{parent.first_name} {parent.last_name}" if parent else "Family",
        invoice_number=invoice.invoice_number,
        period_start=invoice.period_start,
        period_end=invoice.period_end,
        amount=money(payment.amount),
        method=payment.method,
        reference=payment.reference,
        paid_on=payment.paid_on,
        is_void=False,
        invoice_total=money(invoice.total),
        total_paid_to_date=money(invoice.amount_paid or 0),
        balance_remaining=balance_due(invoice),
        recorded_by=None,
    )
