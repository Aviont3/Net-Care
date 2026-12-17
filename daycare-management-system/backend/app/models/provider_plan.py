# Net Care plan subscription (#99)
# ============================================
# What this provider pays Net Care for the app itself. Not family billing:
# tuition invoices live in app/models/billing.py.
#
# One deployment serves one provider, so this table holds a single row.

from sqlalchemy import Boolean, Column, DateTime, Integer, String

from app.models.base import BaseModel


class ProviderSubscription(BaseModel):
    """
    status mirrors Stripe once a subscription exists (trialing, active,
    past_due, unpaid, canceled, incomplete). Before that it is "trialing"
    until trial_ends_at, then "trial_ended".
    """
    __tablename__ = "provider_subscriptions"

    plan = Column(String(20))  # home, center, founding
    interval = Column(String(10))  # month, year
    status = Column(String(20), nullable=False, default="trialing")
    trial_started_at = Column(DateTime, nullable=False)
    trial_ends_at = Column(DateTime, nullable=False)

    stripe_customer_id = Column(String(255), index=True)
    stripe_subscription_id = Column(String(255), index=True)
    stripe_price_id = Column(String(255))
    current_period_end = Column(DateTime)
    cancel_at_period_end = Column(Boolean, nullable=False, default=False)
    canceled_at = Column(DateTime)
    billed_children = Column(Integer)

    trial_ending_notified_at = Column(DateTime)
    trial_ended_notified_at = Column(DateTime)
    payment_failed_invoice_id = Column(String(255))

    def __repr__(self):
        return f"<ProviderSubscription {self.plan} {self.status}>"
