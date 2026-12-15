# Enrollment CRM Models (waitlist pipeline, issue #43)
# ============================================
# Age groups with licensed capacity, editable email templates, a log of every
# email sent (PR 1), and the lead pipeline: leads, their children and a
# timeline of events (PR 2), and waitlist offers (PR 3).

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.models.base import BaseModel


class AgeGroup(BaseModel):
    """
    A licensed age group (e.g. Infant 6 weeks to 15 months) with its capacity.
    Ages are in whole months; a child belongs to the group when
    min_age_months <= age < max_age_months.
    """
    __tablename__ = "age_groups"

    name = Column(String(100), nullable=False, unique=True)
    min_age_months = Column(Integer, nullable=False)
    max_age_months = Column(Integer, nullable=False)
    licensed_capacity = Column(Integer, nullable=False)
    sort_order = Column(Integer, default=0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    def __repr__(self):
        return f"<AgeGroup {self.name} {self.min_age_months}-{self.max_age_months}m cap={self.licensed_capacity}>"


class EmailTemplate(BaseModel):
    """
    An editable email sent at a pipeline stage. `key` is fixed by the code
    (e.g. inquiry_received); subject and body are edited by admins and may use
    {{placeholders}} listed in EMAIL_TEMPLATE_DEFAULTS.
    """
    __tablename__ = "email_templates"

    key = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(100), nullable=False)
    subject = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    def __repr__(self):
        return f"<EmailTemplate {self.key}>"


class EmailLog(BaseModel):
    """One row per email the system tried to send, for the lead timeline and support."""
    __tablename__ = "email_logs"

    to_email = Column(String(255), nullable=False, index=True)
    template_key = Column(String(64), index=True)
    subject = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False)  # sent, logged, failed
    backend = Column(String(20), nullable=False)  # sendgrid, console
    provider_message_id = Column(String(255))
    error = Column(Text)

    def __repr__(self):
        return f"<EmailLog {self.template_key} -> {self.to_email} {self.status}>"


# ── Leads and pipeline (PR 2) ─────────────────────────────────

LEAD_STAGES = ("inquiry", "tour", "applied", "waitlisted", "offered", "enrolled", "lost")
PRIORITY_TIERS = ("sibling", "staff", "standard")


class Lead(BaseModel):
    """
    A prospective family moving through the enrollment pipeline.
    Kept apart from Parent/Child so prospects never show up in attendance,
    ratios or CACFP counts. `status_token` is the secret in the parent's
    status link.
    """
    __tablename__ = "leads"

    parent_first_name = Column(String(100), nullable=False)
    parent_last_name = Column(String(100), nullable=False)
    email = Column(String(255), index=True)
    phone = Column(String(20))
    preferred_contact = Column(String(20))  # email, phone, text
    source = Column(String(50), nullable=False, default="website")  # website, phone, walk_in, referral, other
    heard_about = Column(String(255))
    message = Column(Text)
    notes = Column(Text)

    stage = Column(String(20), nullable=False, default="inquiry", index=True)
    stage_changed_at = Column(DateTime, nullable=False)
    priority_tier = Column(String(20), nullable=False, default="standard")
    waitlist_added_at = Column(DateTime)
    lost_reason = Column(String(255))

    tour_at = Column(DateTime)
    tour_outcome = Column(String(20))  # attended, no_show, cancelled
    tour_reminder_sent_at = Column(DateTime)

    # Waitlist upkeep (PR 3): monthly "still interested?" emails and the
    # parent's answer from their status page.
    last_checkin_sent_at = Column(DateTime)
    interest_confirmed_at = Column(DateTime)

    status_token = Column(String(64), nullable=False, unique=True, index=True)
    assigned_to = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    children = relationship("LeadChild", back_populates="lead", cascade="all, delete-orphan", order_by="LeadChild.created_at")
    events = relationship("LeadEvent", back_populates="lead", cascade="all, delete-orphan", order_by="LeadEvent.created_at")
    offers = relationship("WaitlistOffer", back_populates="lead", cascade="all, delete-orphan", order_by="WaitlistOffer.created_at")
    assignee = relationship("User", foreign_keys=[assigned_to])

    def __repr__(self):
        return f"<Lead {self.parent_last_name} {self.stage}>"


class LeadChild(BaseModel):
    """A child on a lead. Either birth_date or due_date is set."""
    __tablename__ = "lead_children"

    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100))
    birth_date = Column(Date)
    due_date = Column(Date)
    desired_start_date = Column(Date)
    days_needed = Column(String(50))  # e.g. "mon,tue,wed,thu,fri"
    age_group_id = Column(UUID(as_uuid=True), ForeignKey("age_groups.id"), nullable=True, index=True)
    converted_child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=True)

    lead = relationship("Lead", back_populates="children")
    age_group = relationship("AgeGroup")


class LeadEvent(BaseModel):
    """Timeline and audit log for a lead: stage changes, notes, tours, emails, overrides."""
    __tablename__ = "lead_events"

    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String(30), nullable=False)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    detail = Column(Text)

    lead = relationship("Lead", back_populates="events")
    actor = relationship("User", foreign_keys=[actor_id])


# ── Waitlist offers (PR 3) ────────────────────────────────────

OFFER_STATUSES = ("open", "accepted", "declined", "expired", "withdrawn", "enrolled")
# Offers that hold a spot: counted against capacity until they close.
HOLDING_OFFER_STATUSES = ("open", "accepted")


class WaitlistOffer(BaseModel):
    """
    A spot offered to one child on the waitlist. While open or accepted it
    holds a spot in its age group. One open offer per family at a time.
    `enrolled` is set when PR 4 turns the family into an enrolled child.
    """
    __tablename__ = "waitlist_offers"

    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_child_id = Column(UUID(as_uuid=True), ForeignKey("lead_children.id", ondelete="CASCADE"), nullable=False, index=True)
    age_group_id = Column(UUID(as_uuid=True), ForeignKey("age_groups.id"), nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    status = Column(String(20), nullable=False, default="open", index=True)
    responded_at = Column(DateTime)
    response_note = Column(String(255))
    expiring_reminder_sent_at = Column(DateTime)
    note = Column(Text)
    made_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    lead = relationship("Lead", back_populates="offers")
    child = relationship("LeadChild")
    age_group = relationship("AgeGroup")
    maker = relationship("User", foreign_keys=[made_by])

    def __repr__(self):
        return f"<WaitlistOffer {self.status} {self.start_date}>"
