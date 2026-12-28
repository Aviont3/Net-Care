"""Email service for the enrollment CRM (issue #43).

Sends templated emails through one provider and logs every attempt in
`email_logs`. Two backends:

  - console (default): writes the email to the app log, sends nothing.
  - sendgrid: sends through SendGrid using SENDGRID_API_KEY.

Templates live in the `email_templates` table so directors can edit the
wording. Defaults are seeded on first use. Placeholders look like
{{parent_first_name}}; values are inserted as plain text.
"""

import logging
import re
from dataclasses import dataclass
from typing import Dict, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enrollment_crm import EmailLog, EmailTemplate

logger = logging.getLogger(__name__)

# key -> (display name, subject, body, allowed placeholders)
EMAIL_TEMPLATE_DEFAULTS: Dict[str, dict] = {
    "pickup_request": {
        "name": "Pickup needs your signature",
        "subject": "Someone is here to pick up {{child_first_name}}",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "{{person_name}} is at {{center_name}} to pick up {{child_first_name}}. "
            "We need your signature before {{child_first_name}} can leave.\n\n"
            "Sign in to approve or decline: {{portal_link}}\n\n"
            "If you did not expect this, call us right away at {{center_phone}}."
        ),
        "placeholders": ["parent_first_name", "child_first_name", "person_name", "portal_link", "center_name", "center_phone"],
    },
    "inquiry_received": {
        "name": "Inquiry received",
        "subject": "Thanks for your interest in {{center_name}}",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "Thank you for reaching out about care for {{child_first_name}}. "
            "We received your inquiry and will contact you within two business days "
            "to answer questions and set up a tour.\n\n"
            "You can check your status any time here: {{status_link}}\n\n"
            "{{center_name}}\n{{center_phone}}"
        ),
        "placeholders": ["parent_first_name", "child_first_name", "status_link", "center_name", "center_phone"],
    },
    "tour_reminder": {
        "name": "Tour reminder",
        "subject": "Your tour at {{center_name}} is tomorrow",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "This is a reminder that your tour is scheduled for {{tour_time}}. "
            "Please call us at {{center_phone}} if you need to reschedule.\n\n"
            "{{center_name}}"
        ),
        "placeholders": ["parent_first_name", "tour_time", "center_name", "center_phone"],
    },
    "waitlist_added": {
        "name": "Added to waitlist",
        "subject": "{{child_first_name}} is on the {{center_name}} waitlist",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "{{child_first_name}} has been added to our waitlist for the {{age_group}} group. "
            "We will email you as soon as a spot opens.\n\n"
            "See your place in line: {{status_link}}\n\n"
            "{{center_name}}"
        ),
        "placeholders": ["parent_first_name", "child_first_name", "age_group", "status_link", "center_name"],
    },
    "waitlist_checkin": {
        "name": "Monthly waitlist check-in",
        "subject": "Are you still interested in a spot at {{center_name}}?",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "{{child_first_name}} is still on our waitlist. If your plans have changed, "
            "you can update your details or leave the waitlist here: {{status_link}}\n\n"
            "{{center_name}}"
        ),
        "placeholders": ["parent_first_name", "child_first_name", "status_link", "center_name"],
    },
    "spot_offered": {
        "name": "Spot offered",
        "subject": "A spot has opened for {{child_first_name}}",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "Good news: a spot in our {{age_group}} group is available for {{child_first_name}}. "
            "Please accept or decline by {{offer_expires}}: {{status_link}}\n\n"
            "{{center_name}}\n{{center_phone}}"
        ),
        "placeholders": ["parent_first_name", "child_first_name", "age_group", "offer_expires", "status_link", "center_name", "center_phone"],
    },
    "offer_expiring": {
        "name": "Offer expiring",
        "subject": "Reminder: your spot offer expires {{offer_expires}}",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "The spot we offered for {{child_first_name}} is held until {{offer_expires}}. "
            "Please let us know your decision: {{status_link}}\n\n"
            "{{center_name}}"
        ),
        "placeholders": ["parent_first_name", "child_first_name", "offer_expires", "status_link", "center_name"],
    },
    "welcome_enrolled": {
        "name": "Welcome, enrolled",
        "subject": "Welcome to {{center_name}}!",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "We are excited to welcome {{child_first_name}}, starting {{start_date}}. "
            "You will receive a separate invitation to the parent portal.\n\n"
            "{{center_name}}\n{{center_phone}}"
        ),
        "placeholders": ["parent_first_name", "child_first_name", "start_date", "center_name", "center_phone"],
    },
    "invoice_issued": {
        "name": "Invoice issued (billing)",
        "subject": "Your {{center_name}} invoice {{invoice_number}}",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "Your invoice {{invoice_number}} for {{billing_period}} is ready. "
            "The amount due is {{amount_due}}, due {{due_date}}.\n\n"
            "See the details and pay here: {{billing_link}}\n\n"
            "{{center_name}}\n{{center_phone}}"
        ),
        "placeholders": ["parent_first_name", "invoice_number", "billing_period", "amount_due", "due_date", "billing_link", "center_name", "center_phone"],
    },
    "payment_receipt": {
        "name": "Payment receipt (billing)",
        "subject": "Receipt: {{amount_paid}} paid to {{center_name}}",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "Thank you. We received {{amount_paid}} by {{payment_method}} on {{paid_on}} "
            "for invoice {{invoice_number}}. Remaining balance: {{balance_remaining}}.\n\n"
            "Your billing history: {{billing_link}}\n\n"
            "{{center_name}}"
        ),
        "placeholders": ["parent_first_name", "amount_paid", "payment_method", "paid_on", "invoice_number", "balance_remaining", "billing_link", "center_name"],
    },
    "plan_trial_ending": {
        "name": "Net Care plan: free trial ending (to admins)",
        "subject": "Your Net Care free trial ends in {{trial_days_left}} days",
        "body": (
            "Hi,\n\n"
            "Your free Net Care trial for {{center_name}} ends on {{trial_end_date}}. "
            "Choose a plan in Settings to keep everything running: {{settings_link}}\n\n"
            "No card is charged until the trial is over, and you can cancel any time from Settings.\n\n"
            "Net Care"
        ),
        "placeholders": ["center_name", "trial_end_date", "trial_days_left", "settings_link"],
    },
    "plan_trial_ended": {
        "name": "Net Care plan: free trial ended (to admins)",
        "subject": "Your Net Care free trial has ended",
        "body": (
            "Hi,\n\n"
            "The free Net Care trial for {{center_name}} ended on {{trial_end_date}}. "
            "Choose a plan in Settings to keep using Net Care: {{settings_link}}\n\n"
            "Your records are safe, and you can download all of them from Settings at any time.\n\n"
            "Net Care"
        ),
        "placeholders": ["center_name", "trial_end_date", "settings_link"],
    },
    "plan_payment_failed": {
        "name": "Net Care plan: payment failed (to admins)",
        "subject": "Your Net Care payment didn't go through",
        "body": (
            "Hi,\n\n"
            "We couldn't charge {{amount_due}} for {{center_name}}'s Net Care plan. "
            "Stripe will try again over the next few days. To update your card, open Settings: {{settings_link}}\n\n"
            "The bill: {{invoice_link}}\n\n"
            "Net Care"
        ),
        "placeholders": ["center_name", "amount_due", "settings_link", "invoice_link"],
    },
    "center_announcement": {
        "name": "Parent alert (closures, events)",
        "subject": "{{center_name}}: {{announcement_title}}",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "{{announcement_body}}\n\n"
            "See all alerts and the calendar in the parent portal: {{portal_link}}\n\n"
            "{{center_name}}\n{{center_phone}}"
        ),
        "placeholders": ["parent_first_name", "announcement_title", "announcement_body", "portal_link", "center_name", "center_phone"],
    },
    "new_message_parent": {
        "name": "New message for a parent",
        "subject": "New message from {{center_name}}",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "You have a new message about \"{{thread_subject}}\". "
            "For privacy, sign in to the parent portal to read it: {{portal_link}}\n\n"
            "{{center_name}}"
        ),
        "placeholders": ["parent_first_name", "thread_subject", "portal_link", "center_name"],
    },
    "new_message_center": {
        "name": "New parent message (to the center)",
        "subject": "New parent message: {{thread_subject}}",
        "body": (
            "{{parent_name}} sent a message about \"{{thread_subject}}\".\n\n"
            "Read and reply in the inbox: {{inbox_link}}"
        ),
        "placeholders": ["parent_name", "thread_subject", "inbox_link", "center_name"],
    },
    "absence_reported_center": {
        "name": "Absence reported (to the center)",
        "subject": "{{child_first_name}} will be absent {{absence_dates}}",
        "body": (
            "{{parent_name}} reported that {{child_first_name}} will not attend {{absence_dates}}.\n"
            "Reason: {{absence_reason}}\n\n"
            "{{center_name}}"
        ),
        "placeholders": ["parent_name", "child_first_name", "absence_dates", "absence_reason", "center_name"],
    },
    "portal_invite": {
        "name": "Parent portal invite",
        "subject": "Set up your {{center_name}} parent account",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "You can follow your child's day, message us and see bills in the parent portal. "
            "Choose a password to get started: {{account_link}}\n\n"
            "This link is only for you and works once, for the next 14 days.\n\n"
            "{{center_name}}\n{{center_phone}}"
        ),
        "placeholders": ["parent_first_name", "account_link", "center_name", "center_phone"],
    },
    "account_setup": {
        "name": "New staff account",
        "subject": "Set up your {{center_name}} staff account",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "You have a new staff account for {{center_name}}. "
            "Choose a password to get started: {{account_link}}\n\n"
            "This link is only for you and works once, for the next 3 days."
        ),
        "placeholders": ["parent_first_name", "account_link", "center_name"],
    },
    "password_reset": {
        "name": "Password reset",
        "subject": "Reset your {{center_name}} password",
        "body": (
            "Hi {{parent_first_name}},\n\n"
            "Choose a new password here: {{account_link}}\n\n"
            "This link works once, for the next 30 minutes. "
            "If you didn't ask for it, you can ignore this email.\n\n"
            "{{center_name}}"
        ),
        "placeholders": ["parent_first_name", "account_link", "center_name"],
    },
}

_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
_HEADER_UNSAFE = re.compile(r"[\r\n]+")


@dataclass
class RenderedEmail:
    subject: str
    body: str


@dataclass
class SendResult:
    status: str  # sent, logged, failed, skipped
    log_id: Optional[str] = None
    error: Optional[str] = None


def unknown_placeholders(text: str, key: str) -> list:
    """Placeholders in `text` that the template `key` does not support."""
    allowed = set(EMAIL_TEMPLATE_DEFAULTS[key]["placeholders"])
    return sorted({m.group(1) for m in _PLACEHOLDER.finditer(text)} - allowed)


def render(text: str, context: Dict[str, object]) -> str:
    """Replace {{name}} with context values. Missing values become empty strings."""
    return _PLACEHOLDER.sub(lambda m: str(context.get(m.group(1), "") or ""), text)


def center_context() -> Dict[str, str]:
    return {"center_name": settings.DAYCARE_NAME, "center_phone": settings.DAYCARE_PHONE}


def ensure_default_templates(db: Session) -> None:
    """Seed any default template that is missing. Existing edits are kept."""
    existing = {k for (k,) in db.query(EmailTemplate.key).all()}
    added = False
    for key, d in EMAIL_TEMPLATE_DEFAULTS.items():
        if key not in existing:
            db.add(EmailTemplate(key=key, name=d["name"], subject=d["subject"], body=d["body"]))
            added = True
    if added:
        db.commit()


def render_template(db: Session, key: str, context: Dict[str, object]) -> Optional[RenderedEmail]:
    """Render a stored template. Returns None if the key is unknown or the template is turned off."""
    if key not in EMAIL_TEMPLATE_DEFAULTS:
        raise ValueError(f"Unknown email template: {key}")
    ensure_default_templates(db)
    tpl = db.query(EmailTemplate).filter(EmailTemplate.key == key).first()
    if tpl is None or not tpl.is_active:
        return None
    ctx = {**center_context(), **context}
    subject = _HEADER_UNSAFE.sub(" ", render(tpl.subject, ctx)).strip()
    return RenderedEmail(subject=subject, body=render(tpl.body, ctx))


def _send_sendgrid(to_email: str, email: RenderedEmail) -> Optional[str]:
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail

    message = Mail(
        from_email=(settings.SENDGRID_FROM_EMAIL, settings.SENDGRID_FROM_NAME),
        to_emails=to_email,
        subject=email.subject,
        plain_text_content=email.body,
    )
    response = SendGridAPIClient(settings.SENDGRID_API_KEY).send(message)
    if response.status_code >= 300:
        raise RuntimeError(f"SendGrid returned {response.status_code}")
    headers = getattr(response, "headers", None) or {}
    return headers.get("X-Message-Id")


def send_email(db: Session, to_email: str, key: str, context: Dict[str, object]) -> SendResult:
    """
    Render template `key` and send it to `to_email`. Never raises on delivery
    errors: the failure is logged in email_logs and returned, so a bad email
    address never breaks the pipeline action that triggered it.
    """
    email = render_template(db, key, context)
    if email is None:
        return SendResult(status="skipped")

    backend = (settings.EMAIL_BACKEND or "console").lower()
    log = EmailLog(to_email=to_email, template_key=key, subject=email.subject, backend=backend, status="failed")
    try:
        if backend == "sendgrid":
            log.provider_message_id = _send_sendgrid(to_email, email)
            log.status = "sent"
        else:
            logger.info("[email:console] to=%s template=%s subject=%s", to_email, key, email.subject)
            log.status = "logged"
    except Exception as exc:  # delivery problems are recorded, not raised
        logger.warning("Email %s to %s failed: %s", key, to_email, exc)
        log.error = str(exc)[:1000]
    db.add(log)
    db.commit()
    return SendResult(status=log.status, log_id=str(log.id), error=log.error)
