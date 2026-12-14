# Billing Service (#40)
# ============================================
# Works out tuition charges and builds invoices from the app's own data.
# Nothing here talks to a payment provider.

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.billing import Invoice, InvoiceLineItem, Payment, TuitionPlan
from app.models.child import Child, ChildParent, Parent

FREQUENCIES = ("weekly", "biweekly", "monthly")
INVOICE_STATUSES = ("open", "paid", "void")
PAYMENT_METHODS = ("cash", "check", "money_order", "other")
MAX_PERIOD_DAYS = 62

CENT = Decimal("0.01")


def money(value) -> Decimal:
    """Round any number to whole cents."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def month_bounds(year: int, month: int):
    """First and last day of a calendar month."""
    last = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last)


def _monthly_date(anchor_day: int, year: int, month: int) -> date:
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor_day, last))


def charge_dates(plan: TuitionPlan, period_start: date, period_end: date) -> List[date]:
    """
    Dates inside [period_start, period_end] on which the plan charges.

    weekly / biweekly: start_date, then every 7 or 14 days.
    monthly: the start_date's day of the month, clamped to short months
    (a plan that starts on the 31st charges on Feb 28 or 29).
    """
    first = max(period_start, plan.start_date)
    last = min(period_end, plan.end_date) if plan.end_date else period_end
    if first > last:
        return []

    if plan.frequency in ("weekly", "biweekly"):
        step = 7 if plan.frequency == "weekly" else 14
        offset = (first - plan.start_date).days
        k = -(-offset // step)  # ceil
        current = plan.start_date + timedelta(days=k * step)
        dates = []
        while current <= last:
            dates.append(current)
            current += timedelta(days=step)
        return dates

    if plan.frequency == "monthly":
        dates = []
        year, month = first.year, first.month
        while date(year, month, 1) <= last:
            candidate = _monthly_date(plan.start_date.day, year, month)
            if first <= candidate <= last:
                dates.append(candidate)
            month += 1
            if month > 12:
                year, month = year + 1, 1
        return dates

    raise ValueError(f"Unknown frequency: {plan.frequency}")


def billing_parent(db: Session, child_id) -> Optional[Parent]:
    """The parent who receives the child's bill: primary first, else the earliest link."""
    links = (
        db.query(ChildParent)
        .filter(ChildParent.child_id == child_id)
        .order_by(ChildParent.is_primary.desc(), ChildParent.created_at.asc())
        .all()
    )
    return links[0].parent if links else None


def next_invoice_number(db: Session, period_start: date) -> str:
    """INV-YYYYMM-NNNN, counting up within the period's month."""
    prefix = f"INV-{period_start:%Y%m}-"
    existing = (
        db.query(Invoice.invoice_number)
        .filter(Invoice.invoice_number.like(f"{prefix}%"))
        .all()
    )
    highest = 0
    for (number,) in existing:
        try:
            highest = max(highest, int(number[len(prefix):]))
        except ValueError:
            continue
    return f"{prefix}{highest + 1:04d}"


def _line_description(plan: TuitionPlan, child: Child, when: date) -> str:
    name = f"{child.first_name} {child.last_name}"
    if plan.frequency == "monthly":
        return f"{plan.name} for {name}, {when:%B %Y}"
    label = "week" if plan.frequency == "weekly" else "two weeks"
    return f"{plan.name} for {name}, {label} of {when:%b} {when.day}"


def recalculate_totals(invoice: Invoice) -> None:
    subtotal = sum((money(item.amount) for item in invoice.line_items), Decimal("0.00"))
    invoice.subtotal = money(subtotal)
    invoice.total = money(subtotal)


def generate_invoices(
    db: Session,
    period_start: date,
    period_end: date,
    issue_date: date,
    due_date: date,
    created_by=None,
    dry_run: bool = False,
) -> Dict:
    """
    Build one invoice per family for the period from every active tuition
    plan of an active child.

    Safe to run more than once: a family that already has a non-void
    invoice for exactly this period is skipped, never billed twice.
    With dry_run the totals are worked out and nothing is saved.
    """
    plans = (
        db.query(TuitionPlan)
        .join(Child, Child.id == TuitionPlan.child_id)
        .filter(TuitionPlan.is_active.is_(True), Child.is_active.is_(True))
        .all()
    )

    by_parent: Dict = defaultdict(list)
    parents: Dict = {}
    no_parent: List[str] = []
    for plan in plans:
        dates = charge_dates(plan, period_start, period_end)
        if not dates:
            continue
        child = plan.child
        parent = billing_parent(db, child.id)
        if parent is None:
            name = f"{child.first_name} {child.last_name}"
            if name not in no_parent:
                no_parent.append(name)
            continue
        parents[parent.id] = parent
        for when in dates:
            by_parent[parent.id].append((when, child, plan))

    created, skipped = [], []
    for parent_id, charges in by_parent.items():
        parent = parents[parent_id]
        family = f"{parent.first_name} {parent.last_name}"
        existing = (
            db.query(Invoice)
            .filter(
                Invoice.parent_id == parent_id,
                Invoice.period_start == period_start,
                Invoice.period_end == period_end,
                Invoice.status != "void",
            )
            .first()
        )
        if existing:
            skipped.append({"family": family, "invoice_number": existing.invoice_number})
            continue

        charges.sort(key=lambda c: (c[0], c[1].last_name, c[1].first_name))
        total = money(sum((money(plan.amount) for _, _, plan in charges), Decimal("0")))
        summary = {
            "family": family,
            "parent_id": str(parent_id),
            "line_count": len(charges),
            "total": str(total),
        }
        if not dry_run:
            invoice = Invoice(
                parent_id=parent_id,
                invoice_number=next_invoice_number(db, period_start),
                period_start=period_start,
                period_end=period_end,
                issue_date=issue_date,
                due_date=due_date,
                status="open",
                amount_paid=Decimal("0.00"),
                created_by=created_by,
            )
            for order, (when, child, plan) in enumerate(charges):
                invoice.line_items.append(
                    InvoiceLineItem(
                        child_id=child.id,
                        tuition_plan_id=plan.id,
                        item_type="tuition",
                        description=_line_description(plan, child, when),
                        service_date=when,
                        quantity=1,
                        unit_amount=money(plan.amount),
                        amount=money(plan.amount),
                        sort_order=order,
                    )
                )
            recalculate_totals(invoice)
            db.add(invoice)
            db.flush()  # so the next invoice number counts this one
            summary["invoice_id"] = str(invoice.id)
            summary["invoice_number"] = invoice.invoice_number
        created.append(summary)

    if not dry_run:
        db.commit()

    created.sort(key=lambda s: s["family"])
    return {
        "period_start": period_start,
        "period_end": period_end,
        "dry_run": dry_run,
        "created": created,
        "skipped_existing": skipped,
        "children_without_parent": sorted(no_parent),
        "total_billed": str(money(sum((Decimal(s["total"]) for s in created), Decimal("0")))),
    }


# ============================================
# PAYMENTS (recorded by hand; nothing is charged)
# ============================================

class PaymentError(ValueError):
    """A payment can't be recorded or voided as asked."""


def balance_due(invoice: Invoice) -> Decimal:
    if invoice.status == "void":
        return Decimal("0.00")
    return money(money(invoice.total) - money(invoice.amount_paid or 0))


def next_receipt_number(db: Session, paid_on: date) -> str:
    """RCPT-YYYYMM-NNNN, counting up within the month the money came in."""
    prefix = f"RCPT-{paid_on:%Y%m}-"
    highest = 0
    for (number,) in db.query(Payment.receipt_number).filter(Payment.receipt_number.like(f"{prefix}%")).all():
        try:
            highest = max(highest, int(number[len(prefix):]))
        except ValueError:
            continue
    return f"{prefix}{highest + 1:04d}"


def refresh_invoice_payments(invoice: Invoice) -> None:
    """Recount amount_paid from live payments and set paid/open to match."""
    paid = sum((money(p.amount) for p in invoice.payments if not p.is_void), Decimal("0.00"))
    invoice.amount_paid = money(paid)
    if invoice.status == "void":
        return
    invoice.status = "paid" if paid >= money(invoice.total) else "open"


def record_payment(
    db: Session,
    invoice: Invoice,
    amount,
    method: str,
    paid_on: date,
    reference: Optional[str] = None,
    notes: Optional[str] = None,
    recorded_by=None,
) -> Payment:
    """Record money received against an invoice. Overpaying is refused."""
    if invoice.status == "void":
        raise PaymentError("This invoice is void, so it can't take payments")
    if method not in PAYMENT_METHODS:
        raise PaymentError(f"method must be one of: {', '.join(PAYMENT_METHODS)}")
    amount = money(amount)
    if amount <= 0:
        raise PaymentError("amount must be more than zero")
    owed = balance_due(invoice)
    if amount > owed:
        raise PaymentError(f"That's more than the {owed} still owed on this invoice")

    payment = Payment(
        invoice_id=invoice.id,
        parent_id=invoice.parent_id,
        receipt_number=next_receipt_number(db, paid_on),
        amount=amount,
        method=method,
        paid_on=paid_on,
        reference=reference,
        notes=notes,
        recorded_by=recorded_by,
    )
    invoice.payments.append(payment)
    refresh_invoice_payments(invoice)
    db.commit()
    db.refresh(payment)
    return payment


def void_payment(db: Session, payment: Payment, reason: Optional[str] = None) -> Payment:
    """Undo a payment recorded by mistake. The invoice owes that amount again."""
    if payment.is_void:
        raise PaymentError("This payment is already void")
    payment.is_void = True
    payment.void_reason = reason
    refresh_invoice_payments(payment.invoice)
    db.commit()
    db.refresh(payment)
    return payment


def family_balances(db: Session) -> List[Dict]:
    """What each family still owes across all open invoices, largest first."""
    rows: Dict = {}
    for invoice in db.query(Invoice).filter(Invoice.status == "open").all():
        owed = balance_due(invoice)
        if owed <= 0:
            continue
        entry = rows.setdefault(invoice.parent_id, {
            "parent_id": invoice.parent_id,
            "family": f"{invoice.parent.first_name} {invoice.parent.last_name}" if invoice.parent else "Family",
            "balance_due": Decimal("0.00"),
            "open_invoices": 0,
            "oldest_due_date": invoice.due_date,
        })
        entry["balance_due"] = money(entry["balance_due"] + owed)
        entry["open_invoices"] += 1
        entry["oldest_due_date"] = min(entry["oldest_due_date"], invoice.due_date)
    return sorted(rows.values(), key=lambda r: (-r["balance_due"], r["family"]))
