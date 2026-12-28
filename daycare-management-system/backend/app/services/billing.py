# Billing Service (#40)
# ============================================
# Works out tuition charges and builds invoices from the app's own data.
# Nothing here talks to a payment provider.

import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.billing import BillingSettings, ChildSubsidy, Invoice, InvoiceLineItem, Payment, TuitionPlan
from app.models.child import Child, ChildParent, Parent

FREQUENCIES = ("weekly", "biweekly", "monthly")
INVOICE_STATUSES = ("open", "paid", "void")
PAYMENT_METHODS = ("cash", "check", "card", "ach", "other")
PAYMENT_STATUSES = ("pending", "succeeded", "failed", "void")
LINE_ITEM_TYPES = ("tuition", "fee", "discount", "subsidy", "late_fee", "credit")
CHARGE_TYPES = ("tuition", "fee", "late_fee")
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
    return billing_parents_for(db, [child_id]).get(child_id)


def billing_parents_for(db: Session, child_ids) -> Dict:
    """Billing parent for each child id, loaded in one query."""
    ids = [cid for cid in child_ids if cid is not None]
    if not ids:
        return {}
    links = (
        db.query(ChildParent)
        .options(selectinload(ChildParent.parent))
        .filter(ChildParent.child_id.in_(ids))
        .order_by(ChildParent.is_primary.desc(), ChildParent.created_at.asc())
        .all()
    )
    parents = {}
    for link in links:
        if link.child_id not in parents:
            parents[link.child_id] = link.parent
    return parents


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


def get_billing_settings(db: Session) -> BillingSettings:
    """The center's billing policy, created with defaults the first time."""
    row = db.query(BillingSettings).order_by(BillingSettings.created_at.asc()).first()
    if row is None:
        row = BillingSettings(
            invoice_due_days=7,
            late_fee_enabled=False,
            late_fee_type="flat",
            late_fee_amount=Decimal("0.00"),
            late_fee_grace_days=5,
            sibling_discount_enabled=False,
            sibling_discount_type="percent",
            sibling_discount_amount=Decimal("0.00"),
            auto_generate_enabled=False,
            auto_generate_day=1,
            auto_send_invoices=True,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def recalculate_totals(invoice: Invoice) -> None:
    """subtotal is the charges before discounts and credits; total is what is owed."""
    charges = sum(
        (money(i.amount) for i in invoice.line_items if i.item_type in CHARGE_TYPES and money(i.amount) > 0),
        Decimal("0.00"),
    )
    total = sum((money(i.amount) for i in invoice.line_items), Decimal("0.00"))
    invoice.subtotal = money(charges)
    invoice.total = money(max(total, Decimal("0.00")))
    refresh_balance(invoice)


def refresh_balance(invoice: Invoice) -> None:
    """amount_paid from succeeded payments; status follows the balance unless voided."""
    paid = sum(
        (money(p.amount) for p in invoice.payments if p.status == "succeeded"),
        Decimal("0.00"),
    )
    invoice.amount_paid = money(paid)
    if invoice.status == "void":
        return
    invoice.status = "paid" if money(invoice.total) - paid <= 0 else "open"


def balance_due(invoice: Invoice) -> Decimal:
    if invoice.status == "void":
        return Decimal("0.00")
    return money(max(money(invoice.total) - money(invoice.amount_paid or 0), Decimal("0.00")))


def _active_subsidies(db: Session, child_id, period_start: date, period_end: date) -> List[ChildSubsidy]:
    rows = (
        db.query(ChildSubsidy)
        .filter(
            ChildSubsidy.child_id == child_id,
            ChildSubsidy.is_active.is_(True),
            ChildSubsidy.start_date <= period_end,
        )
        .order_by(ChildSubsidy.start_date.asc(), ChildSubsidy.created_at.asc())
        .all()
    )
    return [r for r in rows if r.end_date is None or r.end_date >= period_start]


def _family_lines(db: Session, charges, settings_row: BillingSettings, period_start: date, period_end: date) -> List[dict]:
    """
    Every line for one family's invoice: tuition charges, then sibling
    discounts, then subsidy credits. Discounts and credits are negative and
    never take a child below zero.
    """
    charges.sort(key=lambda c: (c[0], c[1].last_name, c[1].first_name))
    lines: List[dict] = []
    per_child: Dict = {}
    for when, child, plan in charges:
        amount = money(plan.amount)
        lines.append({
            "child_id": child.id,
            "tuition_plan_id": plan.id,
            "item_type": "tuition",
            "description": _line_description(plan, child, when),
            "service_date": when,
            "unit_amount": amount,
            "amount": amount,
        })
        entry = per_child.setdefault(child.id, {"child": child, "total": Decimal("0.00"), "count": 0})
        entry["total"] += amount
        entry["count"] += 1

    # Highest tuition pays full price; each other child gets the sibling discount.
    ordered = sorted(
        per_child.values(),
        key=lambda e: (-e["total"], e["child"].last_name, e["child"].first_name),
    )
    net = {e["child"].id: e["total"] for e in ordered}
    discount_value = money(settings_row.sibling_discount_amount or 0)
    if settings_row.sibling_discount_enabled and discount_value > 0 and len(ordered) > 1:
        for entry in ordered[1:]:
            child = entry["child"]
            if settings_row.sibling_discount_type == "percent":
                off = money(entry["total"] * discount_value / Decimal("100"))
                label = f"{discount_value.normalize():f}%"
            else:
                off = money(discount_value * entry["count"])
                label = f"${discount_value}" + (" per charge" if entry["count"] > 1 else "")
            off = min(off, net[child.id])
            if off <= 0:
                continue
            net[child.id] -= off
            lines.append({
                "child_id": child.id,
                "tuition_plan_id": None,
                "item_type": "discount",
                "description": f"Sibling discount for {child.first_name} {child.last_name} ({label})",
                "service_date": None,
                "unit_amount": -off,
                "amount": -off,
            })

    for entry in ordered:
        child = entry["child"]
        for subsidy in _active_subsidies(db, child.id, period_start, period_end):
            if net[child.id] <= 0:
                break
            if subsidy.amount_type == "percent":
                credit = money(entry["total"] * money(subsidy.amount) / Decimal("100"))
            else:
                credit = money(subsidy.amount)
            credit = min(credit, net[child.id])
            if credit <= 0:
                continue
            net[child.id] -= credit
            case = f", case {subsidy.case_number}" if subsidy.case_number else ""
            lines.append({
                "child_id": child.id,
                "tuition_plan_id": None,
                "item_type": "subsidy",
                "description": f"{subsidy.agency_name} subsidy for {child.first_name} {child.last_name}{case}",
                "service_date": None,
                "unit_amount": -credit,
                "amount": -credit,
            })
    return lines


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
    plan of an active child, with sibling discounts and subsidy credits.

    Safe to run more than once: a family that already has a non-void
    invoice for exactly this period is skipped, never billed twice.
    With dry_run the totals are worked out and nothing is saved.
    """
    settings_row = get_billing_settings(db)
    plans = (
        db.query(TuitionPlan)
        .options(selectinload(TuitionPlan.child))
        .join(Child, Child.id == TuitionPlan.child_id)
        .filter(TuitionPlan.is_active.is_(True), Child.is_active.is_(True))
        .all()
    )

    by_parent: Dict = defaultdict(list)
    parents: Dict = {}
    no_parent: List[str] = []
    billed = billing_parents_for(db, [plan.child_id for plan in plans])
    for plan in plans:
        dates = charge_dates(plan, period_start, period_end)
        if not dates:
            continue
        child = plan.child
        parent = billed.get(child.id)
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

        lines = _family_lines(db, charges, settings_row, period_start, period_end)
        total = money(max(sum((l["amount"] for l in lines), Decimal("0")), Decimal("0")))
        summary = {
            "family": family,
            "parent_id": str(parent_id),
            "line_count": len(lines),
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
            for order, line in enumerate(lines):
                invoice.line_items.append(InvoiceLineItem(quantity=1, sort_order=order, **line))
            recalculate_totals(invoice)
            try:
                with db.begin_nested():
                    db.add(invoice)
                    db.flush()  # so the next invoice number counts this one
            except IntegrityError:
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
                skipped.append({"family": family, "invoice_number": existing.invoice_number if existing else ""})
                continue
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
# LINE ITEMS, PAYMENTS, LATE FEES
# ============================================

class BillingError(ValueError):
    """A billing action that isn't allowed; the message is safe to show."""


def add_line_item(db: Session, invoice: Invoice, item_type: str, description: str, amount, child_id=None) -> InvoiceLineItem:
    """
    Add a one-off fee (positive) or a discount or credit (negative) to an
    invoice that isn't void. A paid invoice reopens if a fee is added.
    """
    if invoice.status == "void":
        raise BillingError("Can't change a void invoice")
    if item_type not in ("fee", "discount", "credit"):
        raise BillingError("item_type must be fee, discount or credit")
    value = money(amount)
    if value <= 0:
        raise BillingError("amount must be more than zero")
    signed = value if item_type == "fee" else -value
    order = max((i.sort_order for i in invoice.line_items), default=-1) + 1
    item = InvoiceLineItem(
        child_id=child_id,
        item_type=item_type,
        description=description,
        quantity=1,
        unit_amount=signed,
        amount=signed,
        sort_order=order,
    )
    invoice.line_items.append(item)
    recalculate_totals(invoice)
    db.commit()
    db.refresh(invoice)
    return item


def record_payment(
    db: Session,
    invoice: Invoice,
    amount,
    method: str,
    paid_on: date,
    reference: Optional[str] = None,
    notes: Optional[str] = None,
    recorded_by=None,
    status: str = "succeeded",
    source: str = "manual",
    stripe_checkout_session_id: Optional[str] = None,
    stripe_payment_intent_id: Optional[str] = None,
    commit: bool = True,
) -> Payment:
    """Record money received against an open invoice. Overpayments are refused."""
    if invoice.status == "void":
        raise BillingError("Can't record a payment on a void invoice")
    if method not in PAYMENT_METHODS:
        raise BillingError(f"method must be one of: {', '.join(PAYMENT_METHODS)}")
    value = money(amount)
    if value <= 0:
        raise BillingError("amount must be more than zero")
    if status == "succeeded" and value > balance_due(invoice):
        raise BillingError(f"That's more than the balance due ({balance_due(invoice)})")
    payment = Payment(
        invoice_id=invoice.id,
        parent_id=invoice.parent_id,
        amount=value,
        method=method,
        status=status,
        source=source,
        paid_on=paid_on,
        reference=reference,
        notes=notes,
        recorded_by=recorded_by,
        stripe_checkout_session_id=stripe_checkout_session_id,
        stripe_payment_intent_id=stripe_payment_intent_id,
    )
    invoice.payments.append(payment)
    refresh_balance(invoice)
    if commit:
        db.commit()
        db.refresh(payment)
    return payment


def set_payment_status(db: Session, payment: Payment, new_status: str, note: Optional[str] = None) -> Payment:
    if new_status not in PAYMENT_STATUSES:
        raise BillingError(f"status must be one of: {', '.join(PAYMENT_STATUSES)}")
    payment.status = new_status
    if note:
        payment.notes = f"{payment.notes}\n{note}" if payment.notes else note
    refresh_balance(payment.invoice)
    db.commit()
    db.refresh(payment)
    return payment


def late_fee_for(invoice: Invoice, settings_row: BillingSettings) -> Decimal:
    value = money(settings_row.late_fee_amount or 0)
    if settings_row.late_fee_type == "percent":
        return money(balance_due(invoice) * value / Decimal("100"))
    return value


def apply_late_fees(db: Session, today: date, dry_run: bool = False) -> Dict:
    """
    Add one late fee to each open invoice with a balance that is more than
    the grace period past due. An invoice never gets a second late fee.
    """
    settings_row = get_billing_settings(db)
    result = {"enabled": bool(settings_row.late_fee_enabled), "dry_run": dry_run, "applied": [], "total_fees": "0.00"}
    if not settings_row.late_fee_enabled or money(settings_row.late_fee_amount or 0) <= 0:
        return result
    cutoff = today - timedelta(days=int(settings_row.late_fee_grace_days or 0))
    candidates = (
        db.query(Invoice)
        .options(selectinload(Invoice.line_items), selectinload(Invoice.payments))
        .filter(Invoice.status == "open", Invoice.due_date < cutoff)
        .order_by(Invoice.due_date.asc(), Invoice.invoice_number.asc())
        .all()
    )
    total = Decimal("0.00")
    for invoice in candidates:
        if balance_due(invoice) <= 0:
            continue
        if any(i.item_type == "late_fee" for i in invoice.line_items):
            continue
        fee = late_fee_for(invoice, settings_row)
        if fee <= 0:
            continue
        total += fee
        result["applied"].append({
            "invoice_id": str(invoice.id),
            "invoice_number": invoice.invoice_number,
            "fee": str(fee),
        })
        if not dry_run:
            order = max((i.sort_order for i in invoice.line_items), default=-1) + 1
            invoice.line_items.append(InvoiceLineItem(
                item_type="late_fee",
                description=f"Late fee (unpaid {int(settings_row.late_fee_grace_days or 0)} days after {invoice.due_date:%b} {invoice.due_date.day})",
                quantity=1,
                unit_amount=fee,
                amount=fee,
                sort_order=order,
            ))
            recalculate_totals(invoice)
    if not dry_run:
        db.commit()
    result["total_fees"] = str(money(total))
    return result


def waive_late_fee(db: Session, invoice: Invoice) -> Invoice:
    """Take the late fee off an invoice. It won't be added again."""
    if invoice.status == "void":
        raise BillingError("Can't change a void invoice")
    net = sum((money(i.amount) for i in invoice.line_items if i.item_type == "late_fee"), Decimal("0.00"))
    if net <= 0:
        raise BillingError("This invoice has no late fee to waive")
    order = max((i.sort_order for i in invoice.line_items), default=-1) + 1
    invoice.line_items.append(InvoiceLineItem(
        item_type="late_fee",
        description="Late fee waived",
        quantity=1,
        unit_amount=-net,
        amount=-net,
        sort_order=order,
    ))
    recalculate_totals(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


def billing_summary(db: Session, today: date) -> Dict:
    """Headline numbers for the billing page."""
    open_invoices = (
        db.query(Invoice)
        .options(selectinload(Invoice.payments))
        .filter(Invoice.status == "open")
        .all()
    )
    outstanding = sum((balance_due(i) for i in open_invoices), Decimal("0.00"))
    overdue = [i for i in open_invoices if i.due_date < today and balance_due(i) > 0]
    month_start = today.replace(day=1)
    collected = (
        db.query(Payment)
        .filter(Payment.status == "succeeded", Payment.paid_on >= month_start, Payment.paid_on <= today)
        .all()
    )
    pending = db.query(Payment).filter(Payment.status == "pending").all()
    return {
        "outstanding": money(outstanding),
        "open_count": len(open_invoices),
        "overdue_amount": money(sum((balance_due(i) for i in overdue), Decimal("0.00"))),
        "overdue_count": len(overdue),
        "collected_this_month": money(sum((money(p.amount) for p in collected), Decimal("0.00"))),
        "pending_amount": money(sum((money(p.amount) for p in pending), Decimal("0.00"))),
    }


def subsidy_report(db: Session, period_start: date, period_end: date) -> List[Dict]:
    """
    Subsidy credits on invoices for periods starting in the range, grouped by
    agency: the amounts to collect from each agency.
    """
    rows = (
        db.query(InvoiceLineItem, Invoice)
        .join(Invoice, Invoice.id == InvoiceLineItem.invoice_id)
        .filter(
            InvoiceLineItem.item_type == "subsidy",
            Invoice.status != "void",
            Invoice.period_start >= period_start,
            Invoice.period_start <= period_end,
        )
        .all()
    )
    by_agency: Dict[str, Dict] = {}
    for item, invoice in rows:
        agency = item.description.split(" subsidy for ")[0]
        entry = by_agency.setdefault(agency, {"agency_name": agency, "total": Decimal("0.00"), "lines": []})
        credit = -money(item.amount)
        entry["total"] += credit
        entry["lines"].append({
            "invoice_number": invoice.invoice_number,
            "description": item.description,
            "amount": money(credit),
        })
    out = sorted(by_agency.values(), key=lambda e: e["agency_name"])
    for entry in out:
        entry["total"] = money(entry["total"])
    return out


# ============================================
# EMAILS
# ============================================

def _invoice_email_context(invoice: Invoice) -> Dict[str, object]:
    from app.core.config import settings

    parent = invoice.parent
    return {
        "parent_first_name": parent.first_name if parent else "",
        "invoice_number": invoice.invoice_number,
        "amount_due": f"${balance_due(invoice):,.2f}",
        "due_date": f"{invoice.due_date:%B} {invoice.due_date.day}, {invoice.due_date.year}",
        "billing_period": f"{invoice.period_start:%b} {invoice.period_start.day} to {invoice.period_end:%b} {invoice.period_end.day}, {invoice.period_end.year}",
        "billing_link": f"{settings.FRONTEND_URL.rstrip('/')}/parent?tab=billing",
    }


def send_invoice_email(db: Session, invoice: Invoice) -> Dict:
    """Email the invoice to the billing parent. Never raises on delivery problems."""
    from app.services.email_service import send_email

    parent = invoice.parent
    if parent is None or not parent.email:
        return {"status": "skipped", "error": "This family has no email address"}
    result = send_email(db, parent.email, "invoice_issued", _invoice_email_context(invoice))
    if result.status in ("sent", "logged"):
        invoice.sent_at = datetime.utcnow()
        db.commit()
    return {"status": result.status, "error": result.error}


def send_receipt_email(db: Session, payment: Payment) -> Dict:
    from app.services.email_service import send_email

    invoice = payment.invoice
    parent = invoice.parent if invoice else None
    if parent is None or not parent.email:
        return {"status": "skipped", "error": "This family has no email address"}
    context = _invoice_email_context(invoice)
    context.update({
        "amount_paid": f"${money(payment.amount):,.2f}",
        "paid_on": f"{payment.paid_on:%B} {payment.paid_on.day}, {payment.paid_on.year}",
        "payment_method": {"ach": "bank transfer", "card": "card"}.get(payment.method, payment.method),
        "balance_remaining": context.pop("amount_due"),
    })
    result = send_email(db, parent.email, "payment_receipt", context)
    return {"status": result.status, "error": result.error}


# ============================================
# DAILY JOB
# ============================================

def run_daily_billing(db: Session, today: date) -> Dict:
    """
    The scheduled job. On or after the billing day each month (once), bill
    the current month and, if set, email the new invoices. Every day, apply
    late fees. Safe to run many times a day.
    """
    settings_row = get_billing_settings(db)
    out: Dict = {"generated": None, "late_fees": None, "emails_sent": 0}
    if settings_row.auto_generate_enabled:
        day = min(max(int(settings_row.auto_generate_day or 1), 1), 28)
        billing_day = today.replace(day=day)
        last = settings_row.last_scheduled_run
        if today >= billing_day and (last is None or last < billing_day):
            period_start, period_end = month_bounds(today.year, today.month)
            due = today + timedelta(days=int(settings_row.invoice_due_days or 0))
            summary = generate_invoices(db, period_start, period_end, issue_date=today, due_date=due)
            out["generated"] = summary
            if settings_row.auto_send_invoices:
                for entry in summary["created"]:
                    invoice = db.query(Invoice).filter(Invoice.invoice_number == entry["invoice_number"]).first()
                    if invoice is not None and send_invoice_email(db, invoice)["status"] in ("sent", "logged"):
                        out["emails_sent"] += 1
            settings_row.last_scheduled_run = today
            db.commit()
    out["late_fees"] = apply_late_fees(db, today)
    return out
