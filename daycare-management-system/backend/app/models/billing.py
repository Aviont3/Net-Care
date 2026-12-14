# Billing Models (#40)
# ============================================
# The daycare's own tuition and invoice records. No payment provider is
# wired up here: these tables only describe what a family owes.

from sqlalchemy import Column, String, Date, Boolean, Text, ForeignKey, Integer, Numeric, UniqueConstraint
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

    def __repr__(self):
        return f"<Invoice {self.invoice_number} {self.total} {self.status}>"


class InvoiceLineItem(BaseModel):
    """A single charge on an invoice, such as one week of tuition."""
    __tablename__ = "invoice_line_items"

    invoice_id = Column(UUID(as_uuid=True), ForeignKey("invoices.id"), nullable=False, index=True)
    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=True, index=True)
    tuition_plan_id = Column(UUID(as_uuid=True), ForeignKey("tuition_plans.id"), nullable=True)
    item_type = Column(String(20), nullable=False, default="tuition")  # tuition, fee, discount, credit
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
