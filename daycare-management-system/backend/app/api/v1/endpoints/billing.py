# Billing Endpoints (#40): tuition plans and invoices
# ============================================
# Admin only. These endpoints keep the daycare's own billing records;
# no payment provider, card or bank details are involved.

from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.billing import Invoice, Payment, Subsidy, TuitionPlan
from app.models.child import Child, Parent
from app.models.user import User
from app.schemas.billing import (
    SubsidyCreate,
    SubsidyResponse,
    SubsidySummary,
    SubsidyUpdate,
    BillingSettingsResponse,
    BillingSettingsUpdate,
    BillingRunRequest,
    BillingRunSummary,
    LateFeeRequest,
    LateFeeSummary,
    FamilyBalance,
    PaymentCreate,
    PaymentResponse,
    PaymentVoidRequest,
    ReceiptResponse,
    InvoiceGenerateRequest,
    InvoiceGenerateSummary,
    InvoiceResponse,
    InvoiceVoidRequest,
    TuitionPlanCreate,
    TuitionPlanResponse,
    TuitionPlanUpdate,
)
from app.services.billing import (
    subsidy_summary,
    PaymentError,
    apply_late_fees,
    get_settings,
    run_scheduled_billing,
    waive_late_fee,
    balance_due,
    family_balances,
    record_payment,
    void_payment,
    INVOICE_STATUSES,
    MAX_PERIOD_DAYS,
    generate_invoices,
    money,
    month_bounds,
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


def _invoice_response(invoice: Invoice) -> InvoiceResponse:
    total = money(invoice.total)
    paid = money(invoice.amount_paid or 0)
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
        total=total,
        amount_paid=paid,
        balance_due=balance_due(invoice),
        notes=invoice.notes,
        created_at=invoice.created_at,
        line_items=list(invoice.line_items),
        payments=list(invoice.payments),
    )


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
    query = db.query(TuitionPlan)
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
# SUBSIDIES AND VOUCHERS
# ============================================

def _subsidy_response(subsidy: Subsidy) -> SubsidyResponse:
    response = SubsidyResponse.model_validate(subsidy)
    if subsidy.child is not None:
        response.child_name = f"{subsidy.child.first_name} {subsidy.child.last_name}"
    return response


@router.get("/subsidies", response_model=List[SubsidyResponse])
async def list_subsidies(
    child_id: Optional[UUID] = None,
    active_only: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Child care assistance and vouchers, optionally for one child."""
    _require_admin(current_user)
    query = db.query(Subsidy)
    if child_id:
        query = query.filter(Subsidy.child_id == child_id)
    if active_only:
        query = query.filter(Subsidy.is_active.is_(True))
    return [_subsidy_response(s) for s in query.order_by(Subsidy.start_date.desc()).all()]


@router.post("/subsidies", response_model=SubsidyResponse, status_code=status.HTTP_201_CREATED)
async def create_subsidy(
    data: SubsidyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record assistance that pays part of a child's tuition."""
    _require_admin(current_user)
    if not db.query(Child).filter(Child.id == data.child_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Child not found")
    subsidy = Subsidy(**data.model_dump(), created_by=current_user.id)
    subsidy.amount = money(subsidy.amount)
    db.add(subsidy)
    db.commit()
    db.refresh(subsidy)
    return _subsidy_response(subsidy)


@router.put("/subsidies/{subsidy_id}", response_model=SubsidyResponse)
async def update_subsidy(
    subsidy_id: UUID,
    data: SubsidyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Change a subsidy, for example a renewed authorization. Issued invoices keep their amounts."""
    _require_admin(current_user)
    subsidy = db.query(Subsidy).filter(Subsidy.id == subsidy_id).first()
    if not subsidy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subsidy not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(subsidy, field, value)
    if subsidy.end_date and subsidy.end_date < subsidy.start_date:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="end_date can't be before start_date",
        )
    subsidy.amount = money(subsidy.amount)
    db.commit()
    db.refresh(subsidy)
    return _subsidy_response(subsidy)


@router.delete("/subsidies/{subsidy_id}", response_model=SubsidyResponse)
async def end_subsidy(
    subsidy_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stop applying a subsidy to new invoices. The record is kept."""
    _require_admin(current_user)
    subsidy = db.query(Subsidy).filter(Subsidy.id == subsidy_id).first()
    if not subsidy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subsidy not found")
    subsidy.is_active = False
    db.commit()
    db.refresh(subsidy)
    return _subsidy_response(subsidy)


@router.get("/subsidies/summary", response_model=SubsidySummary)
async def get_subsidy_summary(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    What each program should pay for a month's invoices, and which
    authorizations end in the next 30 days.
    """
    _require_admin(current_user)
    period_start, period_end = month_bounds(year, month)
    return subsidy_summary(db, period_start, period_end, as_of=date.today())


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
    due_date = data.due_date or max(period_start, issue_date)
    return generate_invoices(
        db,
        period_start=period_start,
        period_end=period_end,
        issue_date=issue_date,
        due_date=due_date,
        created_by=current_user.id,
        dry_run=data.dry_run,
    )


@router.get("/settings", response_model=BillingSettingsResponse)
async def read_billing_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Late fee and sibling discount rules. Both start turned off."""
    _require_admin(current_user)
    return get_settings(db)


@router.put("/settings", response_model=BillingSettingsResponse)
async def update_billing_settings(
    data: BillingSettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Change the billing rules. Invoices already issued are not changed."""
    _require_admin(current_user)
    settings_row = get_settings(db)
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is None:
            continue
        setattr(settings_row, field, money(value) if field in ("late_fee_amount", "sibling_discount_percent") else value)
    db.commit()
    db.refresh(settings_row)
    return settings_row


@router.post("/run", response_model=BillingRunSummary)
async def run_billing_now(
    data: BillingRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Do what the daily billing job does, right now: this month's invoices if
    automatic invoices are on and the invoice day has come, then late fees
    if they're on. Use dry_run to see what would happen.
    """
    _require_admin(current_user)
    return run_scheduled_billing(db, run_date=data.run_date or date.today(), dry_run=data.dry_run)


@router.post("/invoices/late-fees", response_model=LateFeeSummary)
async def charge_late_fees(
    data: LateFeeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Add the late fee once to each open invoice still owing after its due
    date plus the grace days. Use dry_run to see who would be charged.
    """
    _require_admin(current_user)
    return apply_late_fees(db, as_of=data.as_of or date.today(), dry_run=data.dry_run)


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
    query = db.query(Invoice)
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
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return _invoice_response(invoice)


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
    if money(invoice.amount_paid or 0) > 0:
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


# ============================================
# PAYMENTS (recorded by hand; nothing is charged)
# ============================================

@router.post(
    "/invoices/{invoice_id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_payment(
    invoice_id: UUID,
    data: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Record cash, a check or other money already received for an invoice.
    The invoice is marked paid once nothing is left owing.
    """
    _require_admin(current_user)
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    try:
        return record_payment(
            db,
            invoice,
            amount=data.amount,
            method=data.method,
            paid_on=data.paid_on or date.today(),
            reference=(data.reference or "").strip() or None,
            notes=data.notes,
            recorded_by=current_user.id,
        )
    except PaymentError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/payments", response_model=List[PaymentResponse])
async def list_payments(
    parent_id: Optional[UUID] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    include_void: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Payment history, newest first, optionally for one family or date range."""
    _require_admin(current_user)
    query = db.query(Payment)
    if parent_id:
        query = query.filter(Payment.parent_id == parent_id)
    if start_date:
        query = query.filter(Payment.paid_on >= start_date)
    if end_date:
        query = query.filter(Payment.paid_on <= end_date)
    if not include_void:
        query = query.filter(Payment.is_void.is_(False))
    return query.order_by(Payment.paid_on.desc(), Payment.receipt_number.desc()).all()


@router.post("/payments/{payment_id}/void", response_model=PaymentResponse)
async def cancel_payment(
    payment_id: UUID,
    data: PaymentVoidRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Undo a payment entered by mistake. The invoice owes that amount again."""
    _require_admin(current_user)
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    try:
        return void_payment(db, payment, (data.reason or "").strip() or None)
    except PaymentError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/payments/{payment_id}/receipt", response_model=ReceiptResponse)
async def payment_receipt(
    payment_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Everything a printed receipt needs for one payment."""
    _require_admin(current_user)
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    invoice = payment.invoice
    parent = payment.parent
    recorder = payment.recorder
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
        is_void=payment.is_void,
        invoice_total=money(invoice.total),
        total_paid_to_date=money(invoice.amount_paid or 0),
        balance_remaining=balance_due(invoice),
        recorded_by=f"{recorder.first_name} {recorder.last_name}" if recorder else None,
    )


@router.get("/balances", response_model=List[FamilyBalance])
async def list_family_balances(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Families who still owe money, largest balance first."""
    _require_admin(current_user)
    return family_balances(db)


@router.delete("/invoices/{invoice_id}/late-fee", response_model=InvoiceResponse)
async def remove_late_fee(
    invoice_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Waive the late fee on an invoice."""
    _require_admin(current_user)
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    try:
        return _invoice_response(waive_late_fee(db, invoice))
    except PaymentError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
