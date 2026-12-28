# Billing Models (#40)
# ============================================
# The daycare's own tuition and invoice records. No payment provider is
# wired up here: these tables only describe what a family owes.

from sqlalchemy import Column, String, Date, DateTime, Boolean, Text, ForeignKey, Integer, Numeric, UniqueConstraint, Index, text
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
        Index(
            "uq_invoices_parent_period_active",
            "parent_id",
            "period_start",
            "period_end",
            unique=True,
            postgresql_where=text("status <> 'void'"),
            sqlite_where=text("status <> 'void'"),
        ),
    )

    parent_id = Column(UUID(as_uuid=True), ForeignKey("parents.id"), nullable=False, index=True)
    invoice_number = Column(String(32), nullable=False)
    period_start = Column(Date, nullable=False, index=True)
    period_end = Column(Date, nullable=False)
    issue_date = Column(Date, nullable=False)
    due_date = Column(Date, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="open", index=True)
    subtotal = Column(Numeric(10, 2), nullable=False, default=0)
    total = Column(Numeric(10, 2), nullable=False, default=0)
    amount_paid = Column(Numeric(10, 2), nullable=False, default=0)
    notes = Column(Text)
    sent_at = Column(DateTime, nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    parent = relationship("Parent")
    payments = relationship("Payment", back_populates="invoice", order_by="Payment.paid_on")
    line_items = relationship(
        "InvoiceLineItem",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceLineItem.sort_order",
    )

    def __repr__(self):
        return f"<Invoice {self.invoice_number} {self.total} {self.status}>"


class InvoiceLineItem(BaseModel):
    """A single charge on an invoice, such as one week of tuition."""
    __tablename__ = "invoice_line_items"

    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False, index=True)
    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=True, index=True)
    tuition_plan_id = Column(UUID(as_uuid=True), ForeignKey("tuition_plans.id"), nullable=True)
    item_type = Column(String(20), nullable=False, default="tuition")  # tuition, fee, discount, subsidy, late_fee, credit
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


class BillingSettings(BaseModel):
    """
    The center's billing policy. One row; created with defaults on first use.

    Late fees: once an open invoice is more than late_fee_grace_days past its
    due date, one late fee is added (a flat amount, or a percent of the
    balance). Sibling discount: every child after the first in a family gets
    this off their tuition (percent of tuition, or a flat amount per charge).
    """
    __tablename__ = "billing_settings"

    invoice_due_days = Column(Integer, nullable=False, default=7)
    late_fee_enabled = Column(Boolean, nullable=False, default=False)
    late_fee_type = Column(String(10), nullable=False, default="flat")  # flat, percent
    late_fee_amount = Column(Numeric(10, 2), nullable=False, default=0)
    late_fee_grace_days = Column(Integer, nullable=False, default=5)
    sibling_discount_enabled = Column(Boolean, nullable=False, default=False)
    sibling_discount_type = Column(String(10), nullable=False, default="percent")  # percent, flat
    sibling_discount_amount = Column(Numeric(10, 2), nullable=False, default=0)
    auto_generate_enabled = Column(Boolean, nullable=False, default=False)
    auto_generate_day = Column(Integer, nullable=False, default=1)  # day of month, 1-28
    auto_send_invoices = Column(Boolean, nullable=False, default=True)
    last_scheduled_run = Column(Date, nullable=True)


class ChildSubsidy(BaseModel):
    """
    A subsidy or voucher (for example Illinois CCAP) that pays part of a
    child's tuition. On each invoice it becomes a credit line, so the family
    is billed only their share; the credited amount is what to collect from
    the agency.

    amount_type: "fixed" takes `amount` off each invoice for the child,
    "percent" takes that percent of the child's tuition on the invoice.
    The credit never exceeds the child's tuition.
    """
    __tablename__ = "child_subsidies"

    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=False, index=True)
    agency_name = Column(String(150), nullable=False)
    case_number = Column(String(100))
    amount_type = Column(String(10), nullable=False, default="fixed")  # fixed, percent
    amount = Column(Numeric(10, 2), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    notes = Column(Text)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    child = relationship("Child")


class Payment(BaseModel):
    """
    Money received against an invoice: recorded by hand (cash, check) or
    from Stripe (card, ACH). Only succeeded payments count toward
    invoice.amount_paid.

    status: pending (ACH still clearing), succeeded, failed, void.
    """
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("stripe_checkout_session_id", name="uq_payments_stripe_checkout_session_id"),
    )

    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False, index=True)
    parent_id = Column(UUID(as_uuid=True), ForeignKey("parents.id"), nullable=False, index=True)
    amount = Column(Numeric(10, 2), nullable=False)
    method = Column(String(20), nullable=False)  # cash, check, card, ach, other
    status = Column(String(20), nullable=False, default="succeeded", index=True)
    source = Column(String(20), nullable=False, default="manual")  # manual, stripe
    paid_on = Column(Date, nullable=False, index=True)
    reference = Column(String(100))  # check number, Stripe payment id
    notes = Column(Text)
    stripe_checkout_session_id = Column(String(255), nullable=True)
    stripe_payment_intent_id = Column(String(255), nullable=True, index=True)
    recorded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    invoice = relationship("Invoice", back_populates="payments")
    parent = relationship("Parent")

    def __repr__(self):
        return f"<Payment {self.amount} {self.method} {self.status}>"
