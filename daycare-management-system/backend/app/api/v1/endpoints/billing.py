# Billing Endpoints (#40): tuition plans and invoices
# ============================================
# Admin only. These endpoints keep the daycare's own billing records;
# no payment provider, card or bank details are involved.

from datetime import date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.billing import Invoice, TuitionPlan
from app.models.child import Child, Parent
from app.models.user import User
from app.schemas.billing import (
    InvoiceGenerateRequest,
    InvoiceGenerateSummary,
    InvoiceResponse,
    InvoiceVoidRequest,
    TuitionPlanCreate,
    TuitionPlanResponse,
    TuitionPlanUpdate,
)
from app.services.billing import (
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
        balance_due=Decimal("0.00") if invoice.status == "void" else money(total - paid),
        notes=invoice.notes,
        created_at=invoice.created_at,
        line_items=list(invoice.line_items),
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
