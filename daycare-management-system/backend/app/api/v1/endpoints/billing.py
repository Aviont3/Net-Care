# Billing Endpoints (#40): tuition plans and invoices
# ============================================
# Admin only (the router is also staff-only). Plans, invoices, payments
# recorded by hand, late fees, subsidies and the center's billing policy.
# Online card/ACH payments go through Stripe Checkout when keys are set; no
# card or bank details ever touch this app.

from datetime import date, timedelta
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, selectinload

from app.core.security import get_current_user
from app.database import get_db
from app.core.config import settings
from app.models.billing import ChildSubsidy, Invoice, Payment, TuitionPlan
from app.models.child import Child, Parent
from app.models.user import User
from app.schemas.billing import (
    BillingSettingsResponse,
    BillingSettingsUpdate,
    BillingSummary,
    BulkSendResult,
    InvoiceGenerateRequest,
    InvoiceGenerateSummary,
    InvoiceResponse,
    InvoiceVoidRequest,
    LateFeeRequest,
    LateFeeResult,
    LineItemCreate,
    PaymentCreate,
    PaymentResponse,
    PaymentVoidRequest,
    SendResult,
    SubsidyCreate,
    SubsidyReportAgency,
    SubsidyResponse,
    SubsidyUpdate,
    TuitionPlanCreate,
    TuitionPlanResponse,
    TuitionPlanUpdate,
)
from app.services import billing_scheduler, stripe_payments
from app.services.billing import (
    INVOICE_STATUSES,
    MAX_PERIOD_DAYS,
    PAYMENT_STATUSES,
    BillingError,
    add_line_item,
    apply_late_fees,
    balance_due,
    billing_summary,
    generate_invoices,
    get_billing_settings,
    money,
    month_bounds,
    record_payment,
    run_daily_billing,
    send_invoice_email,
    send_receipt_email,
    set_payment_status,
    subsidy_report,
    waive_late_fee,
)

router = APIRouter()


def _require_admin(current_user: User) -> None:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an admin can manage billing",
        )


def _plan_response(plan: TuitionPlan) -> TuitionPlanResponse:
    response = TuitionPlanResponse.model_validate(plan)
    if plan.child is not None:
        response.child_name = f"{plan.child.first_name} {plan.child.last_name}"
    return response


def payment_response(payment: Payment) -> PaymentResponse:
    family = None
    if payment.parent is not None:
        family = f"{payment.parent.first_name} {payment.parent.last_name}"
    return PaymentResponse(
        id=payment.id,
        invoice_id=payment.invoice_id,
        invoice_number=payment.invoice.invoice_number if payment.invoice else None,
        parent_id=payment.parent_id,
        family_name=family,
        amount=money(payment.amount),
        method=payment.method,
        status=payment.status,
        source=payment.source,
        paid_on=payment.paid_on,
        reference=payment.reference,
        notes=payment.notes,
        created_at=payment.created_at,
    )


def invoice_response(invoice: Invoice) -> InvoiceResponse:
    family = None
    if invoice.parent is not None:
        family = f"{invoice.parent.first_name} {invoice.parent.last_name}"
    return InvoiceResponse(
        id=invoice.id,
        parent_id=invoice.parent_id,
        family_name=family,
        invoice_number=invoice.invoice_number,
        period_start=invoice.period_start,
        period_end=invoice.period_end,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        status=invoice.status,
        subtotal=money(invoice.subtotal),
        total=money(invoice.total),
        amount_paid=money(invoice.amount_paid or 0),
        balance_due=balance_due(invoice),
        notes=invoice.notes,
        sent_at=invoice.sent_at,
        created_at=invoice.created_at,
        line_items=list(invoice.line_items),
        payments=[payment_response(p) for p in invoice.payments],
    )


_invoice_response = invoice_response


def _get_invoice(db: Session, invoice_id: UUID) -> Invoice:
    invoice = (
        db.query(Invoice)
        .options(
            selectinload(Invoice.line_items),
            selectinload(Invoice.payments),
            selectinload(Invoice.parent),
        )
        .filter(Invoice.id == invoice_id)
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return invoice


def _bad_request(exc: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# ============================================
# TUITION PLANS
# ============================================

@router.get("/plans", response_model=List[TuitionPlanResponse])
async def list_tuition_plans(
    child_id: Optional[UUID] = None,
    active_only: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Tuition plans, optionally for one child."""
    _require_admin(current_user)
    query = db.query(TuitionPlan).options(selectinload(TuitionPlan.child))
    if child_id:
        query = query.filter(TuitionPlan.child_id == child_id)
    if active_only:
        query = query.filter(TuitionPlan.is_active.is_(True))
    plans = query.order_by(TuitionPlan.start_date.desc()).all()
    return [_plan_response(p) for p in plans]


@router.post("/plans", response_model=TuitionPlanResponse, status_code=status.HTTP_201_CREATED)
async def create_tuition_plan(
    data: TuitionPlanCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Set a recurring tuition charge for a child."""
    _require_admin(current_user)
    child = db.query(Child).filter(Child.id == data.child_id).first()
    if not child:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Child not found")
    plan = TuitionPlan(**data.model_dump(), created_by=current_user.id)
    plan.amount = money(plan.amount)
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return _plan_response(plan)


@router.put("/plans/{plan_id}", response_model=TuitionPlanResponse)
async def update_tuition_plan(
    plan_id: UUID,
    data: TuitionPlanUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Change a plan. Invoices already issued keep their amounts."""
    _require_admin(current_user)
    plan = db.query(TuitionPlan).filter(TuitionPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tuition plan not found")
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(plan, field, value)
    if plan.end_date and plan.end_date < plan.start_date:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date can't be before start_date",
        )
    plan.amount = money(plan.amount)
    db.commit()
    db.refresh(plan)
    return _plan_response(plan)


@router.delete("/plans/{plan_id}", response_model=TuitionPlanResponse)
async def end_tuition_plan(
    plan_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stop a plan from billing again. The record is kept for history."""
    _require_admin(current_user)
    plan = db.query(TuitionPlan).filter(TuitionPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tuition plan not found")
    plan.is_active = False
    db.commit()
    db.refresh(plan)
    return _plan_response(plan)


# ============================================
# INVOICES
# ============================================

@router.post("/invoices/generate", response_model=InvoiceGenerateSummary)
async def generate_period_invoices(
    data: InvoiceGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Bill every family for a period from their active tuition plans.
    Running it again for the same period skips families already billed.
    Use dry_run to preview totals without saving anything.
    """
    _require_admin(current_user)
    if data.year is not None:
        period_start, period_end = month_bounds(data.year, data.month)
    else:
        period_start, period_end = data.period_start, data.period_end
    if period_end < period_start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="period_end can't be before period_start",
        )
    if (period_end - period_start).days + 1 > MAX_PERIOD_DAYS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"A billing period can be at most {MAX_PERIOD_DAYS} days",
        )

    issue_date = date.today()
    policy = get_billing_settings(db)
    due_date = data.due_date or max(period_start, issue_date + timedelta(days=int(policy.invoice_due_days or 0)))
    summary = generate_invoices(
        db,
        period_start=period_start,
        period_end=period_end,
        issue_date=issue_date,
        due_date=due_date,
        created_by=current_user.id,
        dry_run=data.dry_run,
    )
    summary["emails_sent"] = 0
    if data.send and not data.dry_run:
        for entry in summary["created"]:
            invoice = db.query(Invoice).filter(Invoice.id == UUID(entry["invoice_id"])).first()
            if invoice and send_invoice_email(db, invoice)["status"] in ("sent", "logged"):
                summary["emails_sent"] += 1
    return summary


@router.get("/invoices", response_model=List[InvoiceResponse])
async def list_invoices(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    parent_id: Optional[UUID] = None,
    period_start: Optional[date] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Invoices, newest period first."""
    _require_admin(current_user)
    query = db.query(Invoice).options(
        selectinload(Invoice.line_items),
        selectinload(Invoice.payments),
        selectinload(Invoice.parent),
    )
    if status_filter:
        if status_filter not in INVOICE_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"status must be one of: {', '.join(INVOICE_STATUSES)}",
            )
        query = query.filter(Invoice.status == status_filter)
    if parent_id:
        query = query.filter(Invoice.parent_id == parent_id)
    if period_start:
        query = query.filter(Invoice.period_start == period_start)
    invoices = (
        query.order_by(Invoice.period_start.desc(), Invoice.invoice_number.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [_invoice_response(i) for i in invoices]


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return _invoice_response(_get_invoice(db, invoice_id))


@router.post("/invoices/{invoice_id}/void", response_model=InvoiceResponse)
async def void_invoice(
    invoice_id: UUID,
    data: InvoiceVoidRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cancel an invoice that was issued by mistake. Only an open invoice with
    nothing paid on it can be voided. The period can then be billed again.
    """
    _require_admin(current_user)
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    if invoice.status != "open":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only an open invoice can be voided; this one is {invoice.status}",
        )
    if money(invoice.amount_paid or 0) > 0 or any(p.status == "pending" for p in invoice.payments):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This invoice has payments on it and can't be voided",
        )
    invoice.status = "void"
    note = f"Voided on {date.today().isoformat()}"
    if data.reason:
        note += f": {data.reason}"
    invoice.notes = f"{invoice.notes}\n{note}" if invoice.notes else note
    db.commit()
    db.refresh(invoice)
    return _invoice_response(invoice)


@router.post("/invoices/{invoice_id}/line-items", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def add_invoice_line_item(
    invoice_id: UUID,
    data: LineItemCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Add a one-off fee (registration, late pickup, field trip) or a discount or credit."""
    _require_admin(current_user)
    invoice = _get_invoice(db, invoice_id)
    try:
        add_line_item(db, invoice, data.item_type, data.description.strip(), data.amount, data.child_id)
    except BillingError as exc:
        raise _bad_request(exc)
    return _invoice_response(invoice)


@router.post("/invoices/{invoice_id}/waive-late-fee", response_model=InvoiceResponse)
async def waive_invoice_late_fee(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Take the late fee off. A credit line records it, and no new fee is added later."""
    _require_admin(current_user)
    invoice = _get_invoice(db, invoice_id)
    try:
        waive_late_fee(db, invoice)
    except BillingError as exc:
        raise _bad_request(exc)
    return _invoice_response(invoice)


@router.post("/invoices/{invoice_id}/send", response_model=SendResult)
async def send_invoice(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Email the invoice to the family (again, if it was sent before)."""
    _require_admin(current_user)
    invoice = _get_invoice(db, invoice_id)
    if invoice.status == "void":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Can't send a void invoice")
    return send_invoice_email(db, invoice)


@router.post("/invoices/send-unsent", response_model=BulkSendResult)
async def send_unsent_invoices(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Email every open invoice that hasn't been sent yet."""
    _require_admin(current_user)
    result = {"sent": 0, "skipped": 0, "failed": 0}
    invoices = db.query(Invoice).filter(Invoice.status == "open", Invoice.sent_at.is_(None)).all()
    for invoice in invoices:
        outcome = send_invoice_email(db, invoice)["status"]
        key = "sent" if outcome in ("sent", "logged") else ("skipped" if outcome == "skipped" else "failed")
        result[key] += 1
    return result


# ============================================
# PAYMENTS
# ============================================

@router.post("/invoices/{invoice_id}/payments", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def record_invoice_payment(
    invoice_id: UUID,
    data: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record cash, a check or any payment taken outside the app."""
    _require_admin(current_user)
    invoice = _get_invoice(db, invoice_id)
    try:
        payment = record_payment(
            db,
            invoice,
            data.amount,
            method=data.method,
            paid_on=data.paid_on or date.today(),
            reference=data.reference,
            notes=data.notes,
            recorded_by=current_user.id,
        )
    except BillingError as exc:
        raise _bad_request(exc)
    if data.send_receipt:
        send_receipt_email(db, payment)
    db.refresh(invoice)
    return _invoice_response(invoice)


@router.get("/payments", response_model=List[PaymentResponse])
async def list_payments(
    parent_id: Optional[UUID] = None,
    invoice_id: Optional[UUID] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Payment history, newest first."""
    _require_admin(current_user)
    query = db.query(Payment).options(selectinload(Payment.parent), selectinload(Payment.invoice))
    if parent_id:
        query = query.filter(Payment.parent_id == parent_id)
    if invoice_id:
        query = query.filter(Payment.invoice_id == invoice_id)
    if status_filter:
        if status_filter not in PAYMENT_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"status must be one of: {', '.join(PAYMENT_STATUSES)}",
            )
        query = query.filter(Payment.status == status_filter)
    if start_date:
        query = query.filter(Payment.paid_on >= start_date)
    if end_date:
        query = query.filter(Payment.paid_on <= end_date)
    rows = query.order_by(Payment.paid_on.desc(), Payment.created_at.desc()).offset(skip).limit(limit).all()
    return [payment_response(p) for p in rows]


@router.post("/payments/{payment_id}/void", response_model=PaymentResponse)
async def void_payment(
    payment_id: UUID,
    data: PaymentVoidRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Undo a payment recorded by mistake, or a check that bounced. Stripe
    payments are refunded in the Stripe dashboard instead.
    """
    _require_admin(current_user)
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    if payment.source != "manual":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Refund Stripe payments in the Stripe dashboard")
    if payment.status == "void":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This payment is already void")
    note = f"Voided on {date.today().isoformat()}" + (f": {data.reason.strip()}" if data.reason else "")
    set_payment_status(db, payment, "void", note)
    return payment_response(payment)


# ============================================
# LATE FEES, SUMMARY, DAILY JOB
# ============================================

@router.post("/late-fees/apply", response_model=LateFeeResult)
async def apply_overdue_late_fees(
    data: LateFeeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Add the center's late fee to overdue invoices now (it also runs daily)."""
    _require_admin(current_user)
    return apply_late_fees(db, date.today(), dry_run=data.dry_run)


@router.get("/summary", response_model=BillingSummary)
async def get_billing_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    summary = billing_summary(db, date.today())
    summary["online_payments_configured"] = stripe_payments.is_configured()
    return summary


@router.post("/run-daily")
async def run_daily_job_now(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run the daily billing job now: billing-day invoices and late fees."""
    _require_admin(current_user)
    result = run_daily_billing(db, date.today())
    generated = result["generated"]
    return {
        "invoices_created": len(generated["created"]) if generated else 0,
        "emails_sent": result["emails_sent"],
        "late_fees_applied": len(result["late_fees"]["applied"]),
    }


# ============================================
# BILLING POLICY
# ============================================

def _settings_response(row) -> BillingSettingsResponse:
    response = BillingSettingsResponse.model_validate(row)
    response.online_payments_configured = stripe_payments.is_configured()
    response.scheduler_running = billing_scheduler.is_running()
    response.email_backend = (settings.EMAIL_BACKEND or "console").lower()
    return response


@router.get("/settings", response_model=BillingSettingsResponse)
async def get_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    return _settings_response(get_billing_settings(db))


@router.put("/settings", response_model=BillingSettingsResponse)
async def update_settings(
    data: BillingSettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    row = get_billing_settings(db)
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is None:
            continue
        setattr(row, field, value)
    for kind, amount in ((row.late_fee_type, row.late_fee_amount), (row.sibling_discount_type, row.sibling_discount_amount)):
        if kind == "percent" and money(amount or 0) > 100:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A percent can't be more than 100")
    db.commit()
    db.refresh(row)
    return _settings_response(row)


# ============================================
# SUBSIDIES
# ============================================

def _subsidy_response(row: ChildSubsidy) -> SubsidyResponse:
    response = SubsidyResponse.model_validate(row)
    if row.child is not None:
        response.child_name = f"{row.child.first_name} {row.child.last_name}"
    return response


def _get_subsidy(db: Session, subsidy_id: UUID) -> ChildSubsidy:
    row = db.query(ChildSubsidy).filter(ChildSubsidy.id == subsidy_id).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subsidy not found")
    return row


@router.get("/subsidies", response_model=List[SubsidyResponse])
async def list_subsidies(
    child_id: Optional[UUID] = None,
    active_only: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    query = db.query(ChildSubsidy)
    if child_id:
        query = query.filter(ChildSubsidy.child_id == child_id)
    if active_only:
        query = query.filter(ChildSubsidy.is_active.is_(True))
    return [_subsidy_response(r) for r in query.order_by(ChildSubsidy.start_date.desc()).all()]


@router.post("/subsidies", response_model=SubsidyResponse, status_code=status.HTTP_201_CREATED)
async def create_subsidy(
    data: SubsidyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record a subsidy or voucher (for example CCAP) that pays part of a child's tuition."""
    _require_admin(current_user)
    if not db.query(Child).filter(Child.id == data.child_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Child not found")
    row = ChildSubsidy(**data.model_dump(), created_by=current_user.id)
    row.amount = money(row.amount)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _subsidy_response(row)


@router.put("/subsidies/{subsidy_id}", response_model=SubsidyResponse)
async def update_subsidy(
    subsidy_id: UUID,
    data: SubsidyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Change a subsidy. Invoices already issued keep their credits."""
    _require_admin(current_user)
    row = _get_subsidy(db, subsidy_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    if row.end_date and row.end_date < row.start_date:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="end_date can't be before start_date")
    if row.amount_type == "percent" and money(row.amount) > 100:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A percent can't be more than 100")
    row.amount = money(row.amount)
    db.commit()
    db.refresh(row)
    return _subsidy_response(row)


@router.delete("/subsidies/{subsidy_id}", response_model=SubsidyResponse)
async def end_subsidy(
    subsidy_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stop a subsidy from applying to new invoices. The record is kept."""
    _require_admin(current_user)
    row = _get_subsidy(db, subsidy_id)
    row.is_active = False
    db.commit()
    db.refresh(row)
    return _subsidy_response(row)


@router.get("/subsidies/report", response_model=List[SubsidyReportAgency])
async def get_subsidy_report(
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """What each agency owes for the month: the subsidy credits on that month's invoices."""
    _require_admin(current_user)
    start, end = month_bounds(year, month)
    return subsidy_report(db, start, end)
