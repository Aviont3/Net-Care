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

from app.models.billing import BillingSettings, Invoice, InvoiceLineItem, Payment, Subsidy, TuitionPlan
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
    """subtotal is tuition only; total adds fees and takes off discounts."""
    tuition = sum((money(i.amount) for i in invoice.line_items if i.item_type == "tuition"), Decimal("0.00"))
    everything = sum((money(i.amount) for i in invoice.line_items), Decimal("0.00"))
    invoice.subtotal = money(tuition)
    invoice.total = money(max(everything, Decimal("0.00")))


def subsidy_credits(charges, discounts, subsidies_by_child, period_start: date, period_end: date):
    """
    Credit lines for subsidies on a family's charges in one period.

    Each date a subsidy covers takes its amount off, but never more than
    that child's tuition for the period after any sibling discount, so the
    family is not credited more than it was charged. Returns
    (child, subsidy, service_date, amount) tuples with amount negative.
    """
    net_by_child: Dict = {}
    children: Dict = {}
    for _, child, plan in charges:
        children[child.id] = child
        net_by_child[child.id] = net_by_child.get(child.id, Decimal("0.00")) + money(plan.amount)
    for child, amount in discounts:
        net_by_child[child.id] = net_by_child.get(child.id, Decimal("0.00")) + amount

    lines = []
    for child_id, child in sorted(children.items(), key=lambda kv: (kv[1].last_name, kv[1].first_name)):
        room = money(max(net_by_child.get(child_id, Decimal("0.00")), Decimal("0.00")))
        for subsidy in subsidies_by_child.get(child_id, []):
            for when in charge_dates(subsidy, period_start, period_end):
                if room <= 0:
                    break
                amount = min(money(subsidy.amount), room)
                room = money(room - amount)
                lines.append((child, subsidy, when, -amount))
    return lines


def get_settings(db: Session) -> BillingSettings:
    """The single settings row, created with everything turned off if missing."""
    settings_row = db.query(BillingSettings).first()
    if settings_row is None:
        settings_row = BillingSettings(
            late_fee_enabled=False,
            late_fee_amount=Decimal("0.00"),
            late_fee_grace_days=5,
            sibling_discount_enabled=False,
            sibling_discount_percent=Decimal("0.00"),
        )
        db.add(settings_row)
        db.commit()
        db.refresh(settings_row)
    return settings_row


def sibling_discounts(charges, percent: Decimal):
    """
    Discount lines for a family's charges in one period.

    The child with the most tuition in the period pays in full; every other
    child gets `percent` off their tuition for the period. Ties go to the
    child whose name sorts first. Returns (child, plan_ids, amount) tuples
    with amount negative.
    """
    by_child: Dict = {}
    for _, child, plan in charges:
        entry = by_child.setdefault(child.id, {"child": child, "total": Decimal("0.00")})
        entry["total"] += money(plan.amount)
    if len(by_child) < 2 or percent <= 0:
        return []
    ordered = sorted(
        by_child.values(),
        key=lambda e: (-e["total"], e["child"].last_name, e["child"].first_name),
    )
    lines = []
    for entry in ordered[1:]:
        amount = money(entry["total"] * percent / Decimal("100"))
        if amount > 0:
            lines.append((entry["child"], -amount))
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
    plan of an active child.

    Safe to run more than once: a family that already has a non-void
    invoice for exactly this period is skipped, never billed twice.
    With dry_run the totals are worked out and nothing is saved.
    """
    settings_row = get_settings(db)
    discount_percent = (
        money(settings_row.sibling_discount_percent)
        if settings_row.sibling_discount_enabled
        else Decimal("0.00")
    )

    plans = (
        db.query(TuitionPlan)
        .join(Child, Child.id == TuitionPlan.child_id)
        .filter(TuitionPlan.is_active.is_(True), Child.is_active.is_(True))
        .all()
    )

    subsidies_by_child: Dict = defaultdict(list)
    for subsidy in (
        db.query(Subsidy)
        .join(Child, Child.id == Subsidy.child_id)
        .filter(Subsidy.is_active.is_(True), Child.is_active.is_(True))
        .order_by(Subsidy.start_date)
        .all()
    ):
        subsidies_by_child[subsidy.child_id].append(subsidy)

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
        discounts = sibling_discounts(charges, discount_percent)
        credits = subsidy_credits(charges, discounts, subsidies_by_child, period_start, period_end)
        subsidy_total = money(-sum((c[3] for c in credits), Decimal("0")))
        total = money(max(
            sum((money(plan.amount) for _, _, plan in charges), Decimal("0"))
            + sum((amount for _, amount in discounts), Decimal("0"))
            - subsidy_total,
            Decimal("0"),
        ))
        summary = {
            "family": family,
            "parent_id": str(parent_id),
            "line_count": len(charges),
            "discount": str(money(-sum((a for _, a in discounts), Decimal("0")))),
            "subsidy": str(subsidy_total),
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
            for offset, (child, amount) in enumerate(discounts, start=len(charges)):
                invoice.line_items.append(
                    InvoiceLineItem(
                        child_id=child.id,
                        item_type="discount",
                        description=(
                            f"Sibling discount ({discount_percent.normalize():f}%) for "
                            f"{child.first_name} {child.last_name}"
                        ),
                        quantity=1,
                        unit_amount=amount,
                        amount=amount,
                        sort_order=offset,
                    )
                )
            for offset, (child, subsidy, when, amount) in enumerate(
                credits, start=len(charges) + len(discounts)
            ):
                invoice.line_items.append(
                    InvoiceLineItem(
                        child_id=child.id,
                        subsidy_id=subsidy.id,
                        item_type="subsidy",
                        description=f"{subsidy.program_name} for {child.first_name} {child.last_name}",
                        service_date=when,
                        quantity=1,
                        unit_amount=amount,
                        amount=amount,
                        sort_order=offset,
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


# ============================================
# LATE FEES
# ============================================

def late_fee_cutoff(invoice: Invoice, grace_days: int) -> date:
    """The last day an invoice can be paid before a late fee applies."""
    return invoice.due_date + timedelta(days=grace_days)


def apply_late_fees(db: Session, as_of: date, dry_run: bool = False) -> Dict:
    """
    Add the configured late fee, once, to every open invoice with money still
    owed after its due date plus the grace days. Does nothing while late fees
    are turned off in billing settings.
    """
    settings_row = get_settings(db)
    fee = money(settings_row.late_fee_amount)
    grace = int(settings_row.late_fee_grace_days or 0)
    result = {
        "as_of": as_of,
        "dry_run": dry_run,
        "enabled": bool(settings_row.late_fee_enabled) and fee > 0,
        "fee_amount": str(fee),
        "charged": [],
    }
    if not result["enabled"]:
        return result

    for invoice in db.query(Invoice).filter(Invoice.status == "open").order_by(Invoice.invoice_number).all():
        if balance_due(invoice) <= 0:
            continue
        cutoff = late_fee_cutoff(invoice, grace)
        if as_of <= cutoff:
            continue
        if any(item.item_type == "fee" and not item.child_id and item.description.startswith("Late fee")
               for item in invoice.line_items):
            continue
        family = f"{invoice.parent.first_name} {invoice.parent.last_name}" if invoice.parent else "Family"
        result["charged"].append({
            "invoice_id": str(invoice.id),
            "invoice_number": invoice.invoice_number,
            "family": family,
            "balance_before": str(balance_due(invoice)),
        })
        if dry_run:
            continue
        invoice.line_items.append(
            InvoiceLineItem(
                item_type="fee",
                description=f"Late fee (not paid by {cutoff:%b} {cutoff.day})",
                service_date=as_of,
                quantity=1,
                unit_amount=fee,
                amount=fee,
                sort_order=len(invoice.line_items),
            )
        )
        recalculate_totals(invoice)
        refresh_invoice_payments(invoice)

    if not dry_run:
        db.commit()
    result["total_fees"] = str(money(fee * len(result["charged"])))
    return result


def waive_late_fee(db: Session, invoice: Invoice) -> Invoice:
    """Remove the late fee from an invoice."""
    fees = [i for i in invoice.line_items if i.item_type == "fee" and i.description.startswith("Late fee")]
    if not fees:
        raise PaymentError("This invoice has no late fee")
    if invoice.status == "void":
        raise PaymentError("This invoice is void")
    fee_total = sum((money(i.amount) for i in fees), Decimal("0.00"))
    if money(invoice.amount_paid or 0) > money(invoice.total) - fee_total:
        raise PaymentError("Payments already cover part of this late fee; undo that payment first")
    for item in fees:
        invoice.line_items.remove(item)
    recalculate_totals(invoice)
    refresh_invoice_payments(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


# ============================================
# SUBSIDIES
# ============================================

def subsidy_summary(db: Session, period_start: date, period_end: date, as_of: date) -> Dict:
    """
    What each subsidy program should pay for invoices in the period, and
    which subsidy authorizations end within 30 days of as_of.
    """
    rows = (
        db.query(InvoiceLineItem, Invoice, Subsidy)
        .join(Invoice, Invoice.id == InvoiceLineItem.invoice_id)
        .join(Subsidy, Subsidy.id == InvoiceLineItem.subsidy_id)
        .filter(
            InvoiceLineItem.item_type == "subsidy",
            Invoice.status != "void",
            Invoice.period_start >= period_start,
            Invoice.period_start <= period_end,
        )
        .all()
    )
    programs: Dict = {}
    for item, _invoice, subsidy in rows:
        key = (subsidy.program_name, subsidy.payer or "")
        entry = programs.setdefault(key, {
            "program_name": subsidy.program_name,
            "payer": subsidy.payer,
            "children": set(),
            "expected_amount": Decimal("0.00"),
        })
        entry["children"].add(item.child_id)
        entry["expected_amount"] = money(entry["expected_amount"] - money(item.amount))

    ending = (
        db.query(Subsidy)
        .join(Child, Child.id == Subsidy.child_id)
        .filter(
            Subsidy.is_active.is_(True),
            Child.is_active.is_(True),
            Subsidy.end_date.isnot(None),
            Subsidy.end_date >= as_of,
            Subsidy.end_date <= as_of + timedelta(days=30),
        )
        .order_by(Subsidy.end_date)
        .all()
    )
    return {
        "period_start": period_start,
        "period_end": period_end,
        "programs": [
            {
                "program_name": e["program_name"],
                "payer": e["payer"],
                "child_count": len(e["children"]),
                "expected_amount": e["expected_amount"],
            }
            for e in sorted(programs.values(), key=lambda e: e["program_name"])
        ],
        "total_expected": money(sum((e["expected_amount"] for e in programs.values()), Decimal("0"))),
        "ending_soon": [
            {
                "subsidy_id": s.id,
                "child_name": f"{s.child.first_name} {s.child.last_name}",
                "program_name": s.program_name,
                "end_date": s.end_date,
                "days_left": (s.end_date - as_of).days,
            }
            for s in ending
        ],
    }


def run_scheduled_billing(db: Session, run_date: date, dry_run: bool = False) -> Dict:
    """
    The daily billing job. Safe to run every day, or twice in a day:

    - When automatic invoices are on and it's on or after the invoice day,
      create this month's invoices. Families already billed for the month
      are skipped, so later runs only pick up new children or plans.
    - When late fees are on, add them to invoices that are past due plus
      the grace days (each invoice gets the fee once).

    Nothing is charged to anyone; this only writes invoices in the app.
    """
    settings_row = get_settings(db)
    summary: Dict = {
        "run_date": run_date,
        "dry_run": dry_run,
        "invoices_ran": False,
        "invoice_note": "",
        "period_start": None,
        "period_end": None,
        "due_date": None,
        "invoices_created": 0,
        "families_skipped": 0,
        "total_billed": money(0),
        "late_fees_ran": False,
        "late_fees_added": 0,
        "late_fee_total": money(0),
    }

    invoice_day = int(settings_row.invoice_day or 1)
    if not settings_row.auto_invoice_enabled:
        summary["invoice_note"] = "Automatic invoices are off."
    elif run_date.day < invoice_day:
        summary["invoice_note"] = f"Waiting for day {invoice_day} of the month."
    else:
        period_start, period_end = month_bounds(run_date.year, run_date.month)
        due_date = run_date + timedelta(days=int(settings_row.invoice_due_days or 0))
        result = generate_invoices(
            db,
            period_start=period_start,
            period_end=period_end,
            issue_date=run_date,
            due_date=due_date,
            created_by=None,
            dry_run=dry_run,
        )
        summary.update({
            "invoices_ran": True,
            "period_start": period_start,
            "period_end": period_end,
            "due_date": due_date,
            "invoices_created": len(result["created"]),
            "families_skipped": len(result["skipped_existing"]),
            "total_billed": money(result["total_billed"]),
        })
        summary["invoice_note"] = (
            f"{len(result['created'])} new invoice(s) for {run_date:%B %Y}"
            + (f", {len(result['skipped_existing'])} already billed" if result["skipped_existing"] else "")
            + "."
        )

    fees = apply_late_fees(db, as_of=run_date, dry_run=dry_run)
    summary["late_fees_ran"] = bool(fees["enabled"])
    summary["late_fees_added"] = len(fees["charged"])
    summary["late_fee_total"] = money(fees.get("total_fees", 0))

    if not dry_run:
        from datetime import datetime, timezone
        settings_row = get_settings(db)
        note = summary["invoice_note"]
        if summary["late_fees_ran"]:
            note += f" {summary['late_fees_added']} late fee(s) added."
        settings_row.last_run_at = datetime.now(timezone.utc)
        settings_row.last_run_note = note[:255]
        db.commit()
    return summary
