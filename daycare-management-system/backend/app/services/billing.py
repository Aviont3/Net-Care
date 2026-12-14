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

from app.models.billing import Invoice, InvoiceLineItem, TuitionPlan
from app.models.child import Child, ChildParent, Parent

FREQUENCIES = ("weekly", "biweekly", "monthly")
INVOICE_STATUSES = ("open", "paid", "void")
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
