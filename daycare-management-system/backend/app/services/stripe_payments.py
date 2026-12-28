# Stripe online payments for family invoices (#40)
# ============================================
# Optional. With no STRIPE_SECRET_KEY / STRIPE_WEBHOOK_SECRET everything here
# reports "not configured" and the app keeps working with cash and check
# payments recorded by staff.
#
# Flow: a parent asks for a Checkout link for one invoice, pays on Stripe's
# hosted page (card, or ACH bank debit), and Stripe calls our webhook:
#   checkout.session.completed            card paid now, or ACH started (pending)
#   checkout.session.async_payment_succeeded   ACH cleared
#   checkout.session.async_payment_failed      ACH bounced
# The webhook is the only thing that marks money as received.

import logging
import uuid
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.billing import Invoice, Payment
from app.services.billing import (
    BillingError,
    balance_due,
    money,
    record_payment,
    refresh_balance,
    send_receipt_email,
)

logger = logging.getLogger(__name__)

ALLOWED_METHODS = ("card", "us_bank_account")


class StripeNotConfigured(RuntimeError):
    pass


def is_configured() -> bool:
    return bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_WEBHOOK_SECRET)


def payment_method_types() -> List[str]:
    methods = [m.strip() for m in (settings.STRIPE_PAYMENT_METHODS or "").split(",")]
    return [m for m in methods if m in ALLOWED_METHODS] or ["card"]


def _stripe():
    if not is_configured():
        raise StripeNotConfigured("Online payments aren't set up yet")
    import stripe

    stripe.api_key = settings.STRIPE_SECRET_KEY
    return stripe


def create_checkout_session(invoice: Invoice, customer_email: Optional[str]) -> Dict:
    """A Stripe Checkout link for the invoice's current balance."""
    amount = balance_due(invoice)
    if invoice.status != "open" or amount <= 0:
        raise BillingError("This invoice has nothing left to pay")
    stripe = _stripe()
    base = settings.FRONTEND_URL.rstrip("/")
    metadata = {"invoice_id": str(invoice.id), "invoice_number": invoice.invoice_number}
    params = {
        "mode": "payment",
        "payment_method_types": payment_method_types(),
        "line_items": [{
            "price_data": {
                "currency": "usd",
                "unit_amount": int((amount * 100).to_integral_value()),
                "product_data": {"name": f"{settings.DAYCARE_NAME} invoice {invoice.invoice_number}"},
            },
            "quantity": 1,
        }],
        "metadata": metadata,
        "payment_intent_data": {"metadata": metadata},
        "client_reference_id": str(invoice.id),
        "success_url": f"{base}/parent?tab=billing&payment=success",
        "cancel_url": f"{base}/parent?tab=billing&payment=cancelled",
    }
    if customer_email:
        params["customer_email"] = customer_email
    session = stripe.checkout.Session.create(**params)
    return {"id": session["id"], "url": session["url"], "amount": amount}


def construct_event(payload: bytes, signature: Optional[str]):
    """Verify the Stripe signature. Raises ValueError on a bad signature."""
    stripe = _stripe()
    try:
        return stripe.Webhook.construct_event(payload, signature or "", settings.STRIPE_WEBHOOK_SECRET)
    except stripe.SignatureVerificationError as exc:  # type: ignore[attr-defined]
        raise ValueError("Invalid Stripe signature") from exc


def _get(obj, key, default=None):
    try:
        value = obj[key]
    except (KeyError, TypeError):
        return default
    return default if value is None else value


def _method_from_session(session, paid_now: bool) -> str:
    """Cards settle at checkout; a session that completes unpaid is an ACH debit."""
    types = _get(session, "payment_method_types", []) or []
    if not paid_now or list(types) == ["us_bank_account"]:
        return "ach"
    return "card"


def handle_event(db: Session, event) -> Dict:
    """Apply one verified Stripe event. Safe to receive the same event twice."""
    event_type = _get(event, "type", "")
    session = _get(_get(event, "data", {}), "object", {})
    if not event_type.startswith("checkout.session."):
        return {"handled": False, "reason": "ignored event type"}

    session_id = _get(session, "id")
    invoice_id = _get(_get(session, "metadata", {}), "invoice_id")
    payment = db.query(Payment).filter(Payment.stripe_checkout_session_id == session_id).first()
    invoice = None
    if payment is not None:
        invoice = payment.invoice
    elif invoice_id:
        try:
            invoice = db.query(Invoice).filter(Invoice.id == uuid.UUID(str(invoice_id))).first()
        except ValueError:
            invoice = None
    if invoice is None:
        logger.warning("Stripe event %s for unknown invoice %s", event_type, invoice_id)
        return {"handled": False, "reason": "unknown invoice"}

    amount = money(Decimal(int(_get(session, "amount_total", 0))) / Decimal(100))
    intent = _get(session, "payment_intent")
    if isinstance(intent, dict):
        intent = intent.get("id")
    paid_now = _get(session, "payment_status") == "paid"

    if event_type == "checkout.session.completed":
        if payment is not None:
            return {"handled": True, "payment_id": str(payment.id), "status": payment.status}
        status = "succeeded" if paid_now else "pending"
        if status == "succeeded" and amount > balance_due(invoice):
            # Paid twice from two open tabs: keep the money on record, flag it.
            logger.warning("Stripe payment %s exceeds balance on %s", session_id, invoice.invoice_number)
        try:
            payment = _record(db, invoice, amount, session, session_id, intent, status)
        except IntegrityError:
            # Two deliveries of the same Checkout session raced; the unique
            # constraint kept one payment. Treat the loser as already handled.
            db.rollback()
            payment = db.query(Payment).filter(Payment.stripe_checkout_session_id == session_id).first()
            if payment is None:
                raise
            return {"handled": True, "payment_id": str(payment.id), "status": payment.status}
        if status == "succeeded":
            send_receipt_email(db, payment)
        return {"handled": True, "payment_id": str(payment.id), "status": payment.status}

    if payment is None:
        # async result arrived before (or without) the completed event
        try:
            payment = _record(db, invoice, amount, session, session_id, intent, "pending")
        except IntegrityError:
            db.rollback()
            payment = db.query(Payment).filter(Payment.stripe_checkout_session_id == session_id).first()
            if payment is None:
                raise

    if event_type == "checkout.session.async_payment_succeeded":
        if payment.status != "succeeded":
            payment.status = "succeeded"
            refresh_balance(invoice)
            db.commit()
            send_receipt_email(db, payment)
    elif event_type == "checkout.session.async_payment_failed":
        if payment.status == "pending":
            payment.status = "failed"
            payment.notes = "Bank payment failed"
            refresh_balance(invoice)
            db.commit()
    elif event_type == "checkout.session.expired":
        return {"handled": False, "reason": "session expired"}
    return {"handled": True, "payment_id": str(payment.id), "status": payment.status}


def _record(db: Session, invoice: Invoice, amount, session, session_id, intent, status) -> Payment:
    """Stripe already took the money, so this skips the overpayment check."""
    if status == "succeeded" and amount > balance_due(invoice):
        payment = Payment(
            invoice_id=invoice.id,
            parent_id=invoice.parent_id,
            amount=amount,
            method=_method_from_session(session, status == "succeeded" and _get(session, "payment_status") == "paid"),
            status=status,
            source="stripe",
            paid_on=date.today(),
            reference=intent,
            notes="Paid more than the balance; refund the extra in Stripe if needed",
            stripe_checkout_session_id=session_id,
            stripe_payment_intent_id=intent,
        )
        invoice.payments.append(payment)
        refresh_balance(invoice)
        db.commit()
        db.refresh(payment)
        return payment
    return record_payment(
        db,
        invoice,
        amount,
        method=_method_from_session(session, status == "succeeded" and _get(session, "payment_status") == "paid"),
        paid_on=date.today(),
        reference=intent,
        status=status,
        source="stripe",
        stripe_checkout_session_id=session_id,
        stripe_payment_intent_id=intent,
    )
