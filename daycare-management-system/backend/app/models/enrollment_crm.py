# Enrollment CRM Models (waitlist pipeline, issue #43)
# ============================================
# PR 1 of the waitlist CRM: age groups with licensed capacity, editable email
# templates, and a log of every email the system sends. Leads, waitlist and
# offers build on these in later PRs.

from sqlalchemy import Boolean, Column, Integer, String, Text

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
