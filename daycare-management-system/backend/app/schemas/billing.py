# Billing Schemas (#40)
# ============================================

from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, model_validator

Frequency = Literal["weekly", "biweekly", "monthly"]
PaymentMethod = Literal["cash", "check", "money_order", "other"]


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
    discount: Decimal = Decimal("0.00")
    subsidy: Decimal = Decimal("0.00")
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


class InvoiceLineItemResponse(BaseModel):
    id: UUID
    child_id: Optional[UUID] = None
    tuition_plan_id: Optional[UUID] = None
    subsidy_id: Optional[UUID] = None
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
    created_at: datetime
    line_items: List[InvoiceLineItemResponse] = []
    payments: List["PaymentResponse"] = []


class InvoiceVoidRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value):
        return value.strip() if value else value


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    method: PaymentMethod
    paid_on: Optional[date] = None
    reference: Optional[str] = Field(default=None, max_length=64)
    notes: Optional[str] = Field(default=None, max_length=1000)


class PaymentResponse(BaseModel):
    id: UUID
    invoice_id: UUID
    parent_id: UUID
    receipt_number: str
    amount: Decimal
    method: str
    paid_on: date
    reference: Optional[str] = None
    notes: Optional[str] = None
    is_void: bool
    void_reason: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class PaymentVoidRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)


class ReceiptResponse(BaseModel):
    receipt_number: str
    family_name: str
    invoice_number: str
    period_start: date
    period_end: date
    amount: Decimal
    method: str
    reference: Optional[str] = None
    paid_on: date
    is_void: bool
    invoice_total: Decimal
    total_paid_to_date: Decimal
    balance_remaining: Decimal
    recorded_by: Optional[str] = None


class FamilyBalance(BaseModel):
    parent_id: UUID
    family: str
    balance_due: Decimal
    open_invoices: int
    oldest_due_date: date


class BillingSettingsResponse(BaseModel):
    late_fee_enabled: bool
    late_fee_amount: Decimal
    late_fee_grace_days: int
    sibling_discount_enabled: bool
    sibling_discount_percent: Decimal
    auto_invoice_enabled: bool = False
    invoice_day: int = 1
    invoice_due_days: int = 5
    last_run_at: Optional[datetime] = None
    last_run_note: Optional[str] = None

    class Config:
        from_attributes = True


class BillingSettingsUpdate(BaseModel):
    late_fee_enabled: Optional[bool] = None
    late_fee_amount: Optional[Decimal] = Field(default=None, ge=0, le=1000, max_digits=10, decimal_places=2)
    late_fee_grace_days: Optional[int] = Field(default=None, ge=0, le=60)
    sibling_discount_enabled: Optional[bool] = None
    sibling_discount_percent: Optional[Decimal] = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    auto_invoice_enabled: Optional[bool] = None
    invoice_day: Optional[int] = Field(default=None, ge=1, le=28)
    invoice_due_days: Optional[int] = Field(default=None, ge=0, le=60)


class BillingRunRequest(BaseModel):
    run_date: Optional[date] = None
    dry_run: bool = False


class BillingRunSummary(BaseModel):
    run_date: date
    dry_run: bool
    invoices_ran: bool
    invoice_note: str
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    due_date: Optional[date] = None
    invoices_created: int = 0
    families_skipped: int = 0
    total_billed: Decimal = Decimal("0.00")
    late_fees_ran: bool
    late_fees_added: int = 0
    late_fee_total: Decimal = Decimal("0.00")


class LateFeeRequest(BaseModel):
    as_of: Optional[date] = None
    dry_run: bool = False


class LateFeeCharge(BaseModel):
    invoice_id: str
    invoice_number: str
    family: str
    balance_before: Decimal


class LateFeeSummary(BaseModel):
    as_of: date
    dry_run: bool
    enabled: bool
    fee_amount: Decimal
    charged: List[LateFeeCharge]
    total_fees: Decimal = Decimal("0.00")


class SubsidyCreate(BaseModel):
    child_id: UUID
    program_name: str = Field(min_length=1, max_length=100)
    payer: Optional[str] = Field(default=None, max_length=150)
    authorization_number: Optional[str] = Field(default=None, max_length=64)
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


class SubsidyUpdate(BaseModel):
    program_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    payer: Optional[str] = Field(default=None, max_length=150)
    authorization_number: Optional[str] = Field(default=None, max_length=64)
    amount: Optional[Decimal] = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    frequency: Optional[Frequency] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class SubsidyResponse(BaseModel):
    id: UUID
    child_id: UUID
    child_name: Optional[str] = None
    program_name: str
    payer: Optional[str] = None
    authorization_number: Optional[str] = None
    amount: Decimal
    frequency: str
    start_date: date
    end_date: Optional[date] = None
    is_active: bool
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SubsidyProgramTotal(BaseModel):
    program_name: str
    payer: Optional[str] = None
    child_count: int
    expected_amount: Decimal


class SubsidyEndingSoon(BaseModel):
    subsidy_id: UUID
    child_name: str
    program_name: str
    end_date: date
    days_left: int


class SubsidySummary(BaseModel):
    period_start: date
    period_end: date
    programs: List[SubsidyProgramTotal]
    total_expected: Decimal
    ending_soon: List[SubsidyEndingSoon]


# ============================================
# Parent view (read-only)
# ============================================

class ParentInvoiceLine(BaseModel):
    item_type: str
    description: str
    service_date: Optional[date] = None
    amount: Decimal


class ParentPayment(BaseModel):
    id: UUID
    receipt_number: str
    amount: Decimal
    method: str
    paid_on: date
    reference: Optional[str] = None


class ParentInvoice(BaseModel):
    id: UUID
    invoice_number: str
    period_start: date
    period_end: date
    issue_date: date
    due_date: date
    status: str
    total: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    line_items: List[ParentInvoiceLine] = []
    payments: List[ParentPayment] = []


class ParentBillingOverview(BaseModel):
    balance_due: Decimal
    open_invoice_count: int
    next_due_date: Optional[date] = None
    overdue: bool
    invoices: List[ParentInvoice] = []


InvoiceResponse.model_rebuild()
