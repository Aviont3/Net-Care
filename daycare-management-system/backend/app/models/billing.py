# Billing Models (#40)
# ============================================
# The daycare's own tuition and invoice records. No payment provider is
# wired up here: these tables only describe what a family owes.

from sqlalchemy import Column, String, Date, DateTime, Boolean, Text, ForeignKey, Integer, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.models.base import BaseModel


class TuitionPlan(BaseModel):
    """
    A recurring tuition charge for one child.

    frequency is weekly, biweekly or monthly. Charges fall on start_date and
    then every 7 days, every 14 days, or on the same day of each month
    (clamped to the month's last day), until end_date if one is set.
    """
    __tablename__ = "tuition_plans"

    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False, default="Tuition")
    amount = Column(Numeric(10, 2), nullable=False)
    frequency = Column(String(20), nullable=False)  # weekly, biweekly, monthly
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    notes = Column(Text)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    child = relationship("Child")
    creator = relationship("User", foreign_keys=[created_by])

    def __repr__(self):
        return f"<TuitionPlan child_id={self.child_id} {self.amount} {self.frequency}>"


class Invoice(BaseModel):
    """
    One family's bill for one billing period. The family is billed through
    its primary parent (ChildParent.is_primary), falling back to the first
    linked parent.

    status: open, paid, void. Only one non-void invoice exists per parent
    and period, so generating a period twice never double-bills.
    """
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("invoice_number", name="uq_invoices_invoice_number"),
    )

    parent_id = Column(UUID(as_uuid=True), ForeignKey("parents.id"), nullable=False, index=True)
    invoice_number = Column(String(32), nullable=False)
    period_start = Column(Date, nullable=False, index=True)
    period_end = Column(Date, nullable=False)
    issue_date = Column(Date, nullable=False)
    due_date = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, default="open", index=True)
    subtotal = Column(Numeric(10, 2), nullable=False, default=0)
    total = Column(Numeric(10, 2), nullable=False, default=0)
    amount_paid = Column(Numeric(10, 2), nullable=False, default=0)
    notes = Column(Text)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    parent = relationship("Parent")
    line_items = relationship(
        "InvoiceLineItem",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceLineItem.sort_order",
    )
    payments = relationship(
        "Payment",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="Payment.paid_on",
    )

    def __repr__(self):
        return f"<Invoice {self.invoice_number} {self.total} {self.status}>"


class InvoiceLineItem(BaseModel):
    """A single charge on an invoice, such as one week of tuition."""
    __tablename__ = "invoice_line_items"

    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False, index=True)
    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=True, index=True)
    tuition_plan_id = Column(UUID(as_uuid=True), ForeignKey("tuition_plans.id"), nullable=True)
    subsidy_id = Column(UUID(as_uuid=True), ForeignKey("subsidies.id"), nullable=True, index=True)
    item_type = Column(String(20), nullable=False, default="tuition")  # tuition, fee, discount, subsidy
    description = Column(String(255), nullable=False)
    service_date = Column(Date, nullable=True)
    quantity = Column(Integer, nullable=False, default=1)
    unit_amount = Column(Numeric(10, 2), nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)

    invoice = relationship("Invoice", back_populates="line_items")
    child = relationship("Child")

    def __repr__(self):
        return f"<InvoiceLineItem {self.description} {self.amount}>"


class Payment(BaseModel):
    """
    A payment a family made toward an invoice, recorded by hand (cash, check,
    money order and the like). This only records money already received;
    it never charges anyone.
    """
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("receipt_number", name="uq_payments_receipt_number"),
    )

    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False, index=True)
    parent_id = Column(UUID(as_uuid=True), ForeignKey("parents.id"), nullable=False, index=True)
    receipt_number = Column(String(32), nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    method = Column(String(20), nullable=False)  # cash, check, money_order, other
    paid_on = Column(Date, nullable=False, index=True)
    reference = Column(String(64))  # e.g. check number
    notes = Column(Text)
    is_void = Column(Boolean, default=False, nullable=False, index=True)
    void_reason = Column(String(500))
    recorded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    invoice = relationship("Invoice", back_populates="payments")
    parent = relationship("Parent")
    recorder = relationship("User", foreign_keys=[recorded_by])

    def __repr__(self):
        return f"<Payment {self.receipt_number} {self.amount}>"


class BillingSettings(BaseModel):
    """
    The daycare's billing rules. One row. Late fees and the sibling discount
    are both off until an admin turns them on and sets the amounts.
    """
    __tablename__ = "billing_settings"

    late_fee_enabled = Column(Boolean, default=False, nullable=False)
    late_fee_amount = Column(Numeric(10, 2), default=0, nullable=False)
    late_fee_grace_days = Column(Integer, default=5, nullable=False)
    sibling_discount_enabled = Column(Boolean, default=False, nullable=False)
    sibling_discount_percent = Column(Numeric(5, 2), default=0, nullable=False)
    # Automatic monthly run (app/jobs/billing_run.py, called by a daily cron).
    # Off until an admin turns it on.
    auto_invoice_enabled = Column(Boolean, default=False, nullable=False)
    invoice_day = Column(Integer, default=1, nullable=False)        # bill the month on or after this day
    invoice_due_days = Column(Integer, default=5, nullable=False)   # due this many days after the invoice
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    last_run_note = Column(String(255), nullable=True)


class Subsidy(BaseModel):
    """
    Child care assistance or a voucher that pays part of a child's tuition,
    such as a state child care assistance program. Each charge date the
    subsidy covers takes `amount` off the family's invoice, and that money
    is expected from the payer instead.
    """
    __tablename__ = "subsidies"

    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=False, index=True)
    program_name = Column(String(100), nullable=False)
    payer = Column(String(150))
    authorization_number = Column(String(64))
    amount = Column(Numeric(10, 2), nullable=False)
    frequency = Column(String(20), nullable=False)  # weekly, biweekly, monthly
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    notes = Column(Text)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    child = relationship("Child")

    def __repr__(self):
        return f"<Subsidy {self.program_name} child_id={self.child_id} {self.amount}>"
