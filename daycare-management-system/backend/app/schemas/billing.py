# Billing Schemas (#40)
# ============================================

from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, model_validator

Frequency = Literal["weekly", "biweekly", "monthly"]


class TuitionPlanCreate(BaseModel):
    child_id: UUID
    name: str = Field(default="Tuition", min_length=1, max_length=100)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    frequency: Frequency
    start_date: date
    end_date: Optional[date] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def check_dates(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date can't be before start_date")
        return self


class TuitionPlanUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    frequency: Optional[Frequency] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class TuitionPlanResponse(BaseModel):
    id: UUID
    child_id: UUID
    child_name: Optional[str] = None
    name: str
    amount: Decimal
    frequency: str
    start_date: date
    end_date: Optional[date] = None
    is_active: bool
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class InvoiceGenerateRequest(BaseModel):
    """Bill a period. Give year and month, or period_start and period_end."""
    year: Optional[int] = Field(default=None, ge=2000, le=2100)
    month: Optional[int] = Field(default=None, ge=1, le=12)
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    due_date: Optional[date] = None
    dry_run: bool = False
    send: bool = False  # email each new invoice to the family

    @model_validator(mode="after")
    def check_period(self):
        by_month = self.year is not None or self.month is not None
        by_range = self.period_start is not None or self.period_end is not None
        if by_month == by_range:
            raise ValueError("Give either year and month, or period_start and period_end")
        if by_month and (self.year is None or self.month is None):
            raise ValueError("Give both year and month")
        if by_range and (self.period_start is None or self.period_end is None):
            raise ValueError("Give both period_start and period_end")
        return self


class InvoiceGenerateFamily(BaseModel):
    family: str
    parent_id: str
    line_count: int
    total: Decimal
    invoice_id: Optional[str] = None
    invoice_number: Optional[str] = None


class InvoiceGenerateSkipped(BaseModel):
    family: str
    invoice_number: str


class InvoiceGenerateSummary(BaseModel):
    period_start: date
    period_end: date
    dry_run: bool
    created: List[InvoiceGenerateFamily]
    skipped_existing: List[InvoiceGenerateSkipped]
    children_without_parent: List[str]
    total_billed: Decimal
    emails_sent: int = 0


class InvoiceLineItemResponse(BaseModel):
    id: UUID
    child_id: Optional[UUID] = None
    tuition_plan_id: Optional[UUID] = None
    item_type: str
    description: str
    service_date: Optional[date] = None
    quantity: int
    unit_amount: Decimal
    amount: Decimal

    class Config:
        from_attributes = True


class InvoiceResponse(BaseModel):
    id: UUID
    parent_id: UUID
    family_name: Optional[str] = None
    invoice_number: str
    period_start: date
    period_end: date
    issue_date: date
    due_date: date
    status: str
    subtotal: Decimal
    total: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    notes: Optional[str] = None
    sent_at: Optional[datetime] = None
    created_at: datetime
    line_items: List[InvoiceLineItemResponse] = []
    payments: List["PaymentResponse"] = []


class InvoiceVoidRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value):
        return value.strip() if value else value


# ---------- billing policy ----------

class BillingSettingsResponse(BaseModel):
    invoice_due_days: int
    late_fee_enabled: bool
    late_fee_type: str
    late_fee_amount: Decimal
    late_fee_grace_days: int
    sibling_discount_enabled: bool
    sibling_discount_type: str
    sibling_discount_amount: Decimal
    auto_generate_enabled: bool
    auto_generate_day: int
    auto_send_invoices: bool
    last_scheduled_run: Optional[date] = None
    online_payments_configured: bool = False
    scheduler_running: bool = False
    email_backend: str = "console"

    class Config:
        from_attributes = True


class BillingSettingsUpdate(BaseModel):
    invoice_due_days: Optional[int] = Field(default=None, ge=0, le=60)
    late_fee_enabled: Optional[bool] = None
    late_fee_type: Optional[Literal["flat", "percent"]] = None
    late_fee_amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    late_fee_grace_days: Optional[int] = Field(default=None, ge=0, le=60)
    sibling_discount_enabled: Optional[bool] = None
    sibling_discount_type: Optional[Literal["percent", "flat"]] = None
    sibling_discount_amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    auto_generate_enabled: Optional[bool] = None
    auto_generate_day: Optional[int] = Field(default=None, ge=1, le=28)
    auto_send_invoices: Optional[bool] = None

    @model_validator(mode="after")
    def check_percent(self):
        for kind, amount in (
            (self.late_fee_type, self.late_fee_amount),
            (self.sibling_discount_type, self.sibling_discount_amount),
        ):
            if kind == "percent" and amount is not None and amount > 100:
                raise ValueError("A percent can't be more than 100")
        return self


# ---------- subsidies ----------

class SubsidyCreate(BaseModel):
    child_id: UUID
    agency_name: str = Field(min_length=1, max_length=150)
    case_number: Optional[str] = Field(default=None, max_length=100)
    amount_type: Literal["fixed", "percent"] = "fixed"
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    start_date: date
    end_date: Optional[date] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def check(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date can't be before start_date")
        if self.amount_type == "percent" and self.amount > 100:
            raise ValueError("A percent can't be more than 100")
        return self


class SubsidyUpdate(BaseModel):
    agency_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    case_number: Optional[str] = Field(default=None, max_length=100)
    amount_type: Optional[Literal["fixed", "percent"]] = None
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class SubsidyResponse(BaseModel):
    id: UUID
    child_id: UUID
    child_name: Optional[str] = None
    agency_name: str
    case_number: Optional[str] = None
    amount_type: str
    amount: Decimal
    start_date: date
    end_date: Optional[date] = None
    is_active: bool
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SubsidyReportLine(BaseModel):
    invoice_number: str
    description: str
    amount: Decimal


class SubsidyReportAgency(BaseModel):
    agency_name: str
    total: Decimal
    lines: List[SubsidyReportLine]


# ---------- line items and payments ----------

class LineItemCreate(BaseModel):
    item_type: Literal["fee", "discount", "credit"]
    description: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    child_id: Optional[UUID] = None


PaymentMethod = Literal["cash", "check", "card", "ach", "other"]


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    method: PaymentMethod
    paid_on: Optional[date] = None
    reference: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = None
    send_receipt: bool = True


class PaymentResponse(BaseModel):
    id: UUID
    invoice_id: UUID
    invoice_number: Optional[str] = None
    parent_id: UUID
    family_name: Optional[str] = None
    amount: Decimal
    method: str
    status: str
    source: str
    paid_on: date
    reference: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime


class PaymentVoidRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)


class LateFeeApplied(BaseModel):
    invoice_id: str
    invoice_number: str
    fee: Decimal


class LateFeeResult(BaseModel):
    enabled: bool
    dry_run: bool
    applied: List[LateFeeApplied]
    total_fees: Decimal


class LateFeeRequest(BaseModel):
    dry_run: bool = False


class SendResult(BaseModel):
    status: str
    error: Optional[str] = None


class BulkSendResult(BaseModel):
    sent: int
    skipped: int
    failed: int


class BillingSummary(BaseModel):
    outstanding: Decimal
    open_count: int
    overdue_amount: Decimal
    overdue_count: int
    collected_this_month: Decimal
    pending_amount: Decimal
    online_payments_configured: bool


class CheckoutResponse(BaseModel):
    url: str
    amount: Decimal


class ParentBillingConfig(BaseModel):
    online_payments: bool
    payment_methods: List[str]


InvoiceResponse.model_rebuild()
