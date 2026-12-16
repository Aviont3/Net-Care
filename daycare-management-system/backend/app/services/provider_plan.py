# Net Care plan billing (#99)
# ============================================
# The provider paying Net Care for the app: a 30-day free trial, then a
# Stripe subscription on Net Care's own Stripe account. Optional: with no
# NETCARE_STRIPE_SECRET_KEY / NETCARE_STRIPE_WEBHOOK_SECRET this reports
# enabled=False and the app shows no plan card, no banner, and charges
# nothing.
#
# Flow
#   1. The trial starts the first time an admin opens Settings with plan
#      billing turned on. No card is needed during the trial.
#   2. The admin picks a plan; we open Stripe Checkout. If trial days are
#      left, Stripe holds the card and charges when the trial ends.
#   3. Stripe calls our webhook; that is the only thing that changes the
#      subscription status here.
#   4. Cancel is one button: the plan stays on until the end of the paid
#      period, then stops. No phone call, and the data export stays open.
#
# Net Care's Stripe account is shared by every provider, so each server
# ignores events for customers and subscriptions that aren't its own.

import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.child import Child
from app.models.provider_plan import ProviderSubscription
from app.models.user import User
from app.services import plan_catalog as catalog

logger = logging.getLogger(__name__)

# Stripe statuses that mean "has a plan" (a new checkout is refused).
LIVE_STATUSES = ("trialing", "active", "past_due", "unpaid", "incomplete")
TRIAL_WARNING_DAYS = 3
# Stripe Checkout needs a trial end at least 48 hours away.
MIN_TRIAL_SECONDS = 49 * 3600
FOUNDING_CACHE_SECONDS = 600

_founding_cache: Dict = {"at": 0.0, "taken": None}


class PlanError(ValueError):
    pass


class PlanNotConfigured(RuntimeError):
    pass


def is_configured() -> bool:
    return bool(settings.NETCARE_STRIPE_SECRET_KEY and settings.NETCARE_STRIPE_WEBHOOK_SECRET)


def _stripe():
    if not is_configured():
        raise PlanNotConfigured("Plan billing isn't set up yet")
    import stripe

    stripe.api_key = settings.NETCARE_STRIPE_SECRET_KEY
    return stripe


def _get(obj, key, default=None):
    try:
        value = obj[key]
    except (KeyError, TypeError, AttributeError):
        return default
    return default if value is None else value


def _ts(value) -> Optional[datetime]:
    return datetime.utcfromtimestamp(int(value)) if value else None


# ============================================
# LOCAL STATE
# ============================================

def get_subscription(db: Session, now: Optional[datetime] = None) -> ProviderSubscription:
    """The single plan row, created (and the trial started) on first use."""
    row = db.query(ProviderSubscription).order_by(ProviderSubscription.created_at).first()
    if row is None:
        now = now or datetime.utcnow()
        row = ProviderSubscription(
            status="trialing",
            trial_started_at=now,
            trial_ends_at=now + timedelta(days=catalog.TRIAL_DAYS),
            cancel_at_period_end=False,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def effective_status(row: ProviderSubscription, now: Optional[datetime] = None) -> str:
    now = now or datetime.utcnow()
    if not row.stripe_subscription_id:
        return "trialing" if now < row.trial_ends_at else "trial_ended"
    return row.status or "incomplete"


def enrolled_children(db: Session) -> int:
    return db.query(Child).filter(Child.is_active == True).count()  # noqa: E712


def _days_left(until: Optional[datetime], now: datetime) -> Optional[int]:
    if until is None:
        return None
    seconds = (until - now).total_seconds()
    return max(0, int((seconds + 86399) // 86400))


def _fmt_date(value: Optional[datetime]) -> str:
    return f"{value:%B} {value.day}, {value.year}" if value else ""


def child_warning(plan: Optional[str], children: int) -> Optional[str]:
    """A soft warning only: nobody is blocked from enrolling a child."""
    if plan is None:
        return None
    limits = catalog.plan_limits(plan)
    if limits["per_extra_child"] is None and children > limits["included_children"]:
        return (
            f"You have {children} children enrolled. {catalog.plan_name(plan)} covers up to "
            f"{limits['included_children']}; the Center plan fits larger programs."
        )
    return None


def banner(status: str, row: ProviderSubscription, now: datetime) -> Optional[Dict]:
    """The one line shown at the top of admin pages, or None."""
    if status == "trialing" and not row.stripe_subscription_id:
        days = _days_left(row.trial_ends_at, now)
        if days is not None and days <= 7:
            return {"tone": "info", "text": f"Your free trial ends in {days} day{'s' if days != 1 else ''}. Choose a plan in Settings to keep going."}
        return None
    if status == "trial_ended":
        return {"tone": "warning", "text": "Your free trial has ended. Choose a plan in Settings to keep using Net Care."}
    if status in ("past_due", "unpaid"):
        return {"tone": "warning", "text": "Your last Net Care payment didn't go through. Update your card in Settings."}
    if status == "incomplete":
        return {"tone": "warning", "text": "Your plan isn't active yet. Finish checkout in Settings."}
    if status == "canceled":
        return {"tone": "info", "text": "Your Net Care plan has ended. You can still export your data, or choose a plan in Settings."}
    return None


def status_payload(db: Session, now: Optional[datetime] = None) -> Dict:
    if not is_configured():
        return {"enabled": False}
    now = now or datetime.utcnow()
    row = get_subscription(db, now)
    status = effective_status(row, now)
    children = enrolled_children(db)
    has_plan = bool(row.stripe_subscription_id) and status in LIVE_STATUSES
    taken = founding_spots_taken()
    spots = catalog.FOUNDING_OFFER["spots"]
    founding_open = catalog.FOUNDING_OFFER["enabled"] and taken is not None and taken < spots
    options = []
    for opt in catalog.options():
        if opt["plan"] == "founding" and not founding_open and row.plan != "founding":
            continue
        opt = dict(opt)
        opt["estimated_total"] = float(catalog.estimate(opt["plan"], opt["interval"], children))
        opt["warning"] = child_warning(opt["plan"], children)
        opt["current"] = has_plan and row.plan == opt["plan"] and row.interval == opt["interval"]
        options.append(opt)
    return {
        "enabled": True,
        "status": status,
        "has_plan": has_plan,
        "plan": row.plan,
        "plan_name": catalog.plan_name(row.plan) if row.plan else None,
        "interval": row.interval,
        "trial_ends_at": row.trial_ends_at.isoformat(),
        "trial_days_left": _days_left(row.trial_ends_at, now) if status == "trialing" else None,
        "current_period_end": row.current_period_end.isoformat() if row.current_period_end else None,
        "cancel_at_period_end": bool(row.cancel_at_period_end),
        "children_enrolled": children,
        "warning": child_warning(row.plan, children) if has_plan else None,
        "banner": banner(status, row, now),
        "founding": {
            "enabled": bool(catalog.FOUNDING_OFFER["enabled"]),
            "spots": spots,
            "spots_left": max(0, spots - taken) if taken is not None else None,
            "monthly": float(catalog.FOUNDING_OFFER["monthly"]),
        },
        "options": options,
        "trial_days": catalog.TRIAL_DAYS,
    }


# ============================================
# STRIPE PRICES AND THE FOUNDING COUNTER
# ============================================

def ensure_price(plan: str, interval: str) -> str:
    """The Stripe price id for a plan, created on first use."""
    stripe = _stripe()
    key = catalog.lookup_key(plan, interval)
    found = stripe.Price.list(lookup_keys=[key], active=True, limit=1)
    data = _get(found, "data", []) or []
    if data:
        return data[0]["id"]
    price = stripe.Price.create(**catalog.stripe_price_params(plan, interval))
    return price["id"]


def founding_spots_taken() -> Optional[int]:
    """How many providers hold a founding-member plan right now, across every
    Net Care server (they share one Stripe account). None if Stripe can't be
    asked, in which case the offer is hidden rather than oversold."""
    if not catalog.FOUNDING_OFFER["enabled"] or not is_configured():
        return None
    if _founding_cache["taken"] is not None and time.time() - _founding_cache["at"] < FOUNDING_CACHE_SECONDS:
        return _founding_cache["taken"]
    try:
        stripe = _stripe()
        result = stripe.Subscription.search(query="metadata['netcare_plan']:'founding'", limit=100)
        taken = sum(
            1 for sub in result.auto_paging_iter()
            if _get(sub, "status") in ("trialing", "active", "past_due", "unpaid")
        )
    except Exception:
        logger.exception("Could not count founding-member plans")
        return None
    _founding_cache.update(at=time.time(), taken=taken)
    return taken


def reset_founding_cache() -> None:
    _founding_cache.update(at=0.0, taken=None)


def _quantity(db: Session, plan: str) -> int:
    if catalog.plan_limits(plan)["per_extra_child"] is None:
        return 1
    return max(1, enrolled_children(db))


def _check_choice(plan: str, interval: str, row: ProviderSubscription) -> None:
    if not catalog.is_offered(plan, interval):
        raise PlanError("That plan isn't available")
    if plan == "founding" and row.plan != "founding":
        taken = founding_spots_taken()
        if taken is None or taken >= catalog.FOUNDING_OFFER["spots"]:
            raise PlanError("The founding-member offer is full")


# ============================================
# ACTIONS (admin only, checked by the endpoint)
# ============================================

def create_checkout(db: Session, plan: str, interval: str, admin: User, now: Optional[datetime] = None) -> Dict:
    now = now or datetime.utcnow()
    row = get_subscription(db, now)
    if row.stripe_subscription_id and effective_status(row, now) in LIVE_STATUSES:
        raise PlanError("You already have a plan. Use Change plan or Manage billing instead.")
    _check_choice(plan, interval, row)
    stripe = _stripe()
    price_id = ensure_price(plan, interval)
    base = settings.FRONTEND_URL.rstrip("/")
    metadata = {
        "netcare_plan": plan,
        "netcare_interval": interval,
        "netcare_subscription_row": str(row.id),
        "daycare_name": settings.DAYCARE_NAME,
    }
    subscription_data: Dict = {"metadata": metadata}
    # Trial days left carry over; a provider coming back after cancelling
    # doesn't get a second trial.
    if not row.stripe_subscription_id and (row.trial_ends_at - now).total_seconds() > MIN_TRIAL_SECONDS:
        subscription_data["trial_end"] = int((row.trial_ends_at - datetime(1970, 1, 1)).total_seconds())
    params: Dict = {
        "mode": "subscription",
        "line_items": [{"price": price_id, "quantity": _quantity(db, plan)}],
        "client_reference_id": str(row.id),
        "metadata": metadata,
        "subscription_data": subscription_data,
        "allow_promotion_codes": True,
        "success_url": f"{base}/settings?plan=success",
        "cancel_url": f"{base}/settings?plan=cancelled",
    }
    if row.stripe_customer_id:
        params["customer"] = row.stripe_customer_id
    elif admin.email:
        params["customer_email"] = admin.email
    session = stripe.checkout.Session.create(**params)
    return {"url": session["url"], "id": session["id"]}


def _require_subscription(row: ProviderSubscription) -> None:
    if not row.stripe_subscription_id or row.status == "canceled":
        raise PlanError("There's no active plan to change")


def set_cancel(db: Session, cancel: bool) -> ProviderSubscription:
    """Cancel at the end of the paid period, or undo that."""
    row = get_subscription(db)
    _require_subscription(row)
    stripe = _stripe()
    sub = stripe.Subscription.modify(row.stripe_subscription_id, cancel_at_period_end=cancel)
    sync_subscription(db, row, sub)
    return row


def change_plan(db: Session, plan: str, interval: str) -> ProviderSubscription:
    row = get_subscription(db)
    _require_subscription(row)
    if row.plan == plan and row.interval == interval:
        raise PlanError("You're already on that plan")
    _check_choice(plan, interval, row)
    stripe = _stripe()
    current = stripe.Subscription.retrieve(row.stripe_subscription_id)
    items = _get(_get(current, "items", {}), "data", []) or []
    if not items:
        raise PlanError("Couldn't read your current plan from Stripe")
    sub = stripe.Subscription.modify(
        row.stripe_subscription_id,
        items=[{"id": items[0]["id"], "price": ensure_price(plan, interval), "quantity": _quantity(db, plan)}],
        metadata={"netcare_plan": plan, "netcare_interval": interval, "netcare_subscription_row": str(row.id)},
        proration_behavior="create_prorations",
        cancel_at_period_end=False,
    )
    sync_subscription(db, row, sub)
    return row


def portal_url(db: Session) -> str:
    """Stripe's billing page: update the card, see receipts."""
    row = get_subscription(db)
    if not row.stripe_customer_id:
        raise PlanError("There's no billing account yet. Choose a plan first.")
    stripe = _stripe()
    session = stripe.billing_portal.Session.create(
        customer=row.stripe_customer_id,
        return_url=f"{settings.FRONTEND_URL.rstrip('/')}/settings",
    )
    return session["url"]


def list_invoices(db: Session) -> List[Dict]:
    row = get_subscription(db)
    if not row.stripe_customer_id:
        return []
    stripe = _stripe()
    result = stripe.Invoice.list(customer=row.stripe_customer_id, limit=24)
    out = []
    for inv in _get(result, "data", []) or []:
        out.append({
            "id": inv["id"],
            "number": _get(inv, "number"),
            "date": _ts(_get(inv, "created")).isoformat() if _get(inv, "created") else None,
            "amount": _get(inv, "amount_due", 0) / 100,
            "amount_paid": _get(inv, "amount_paid", 0) / 100,
            "status": _get(inv, "status"),
            "url": _get(inv, "hosted_invoice_url"),
            "pdf": _get(inv, "invoice_pdf"),
        })
    return out


# ============================================
# WEBHOOK
# ============================================

def construct_event(payload: bytes, signature: Optional[str]):
    stripe = _stripe()
    try:
        return stripe.Webhook.construct_event(payload, signature or "", settings.NETCARE_STRIPE_WEBHOOK_SECRET)
    except stripe.SignatureVerificationError as exc:  # type: ignore[attr-defined]
        raise ValueError("Invalid Stripe signature") from exc


def sync_subscription(db: Session, row: ProviderSubscription, sub) -> None:
    """Copy a Stripe subscription onto our row."""
    row.stripe_subscription_id = _get(sub, "id", row.stripe_subscription_id)
    customer = _get(sub, "customer")
    if isinstance(customer, dict):
        customer = customer.get("id")
    if customer:
        row.stripe_customer_id = customer
    row.status = _get(sub, "status", row.status)
    items = _get(_get(sub, "items", {}), "data", []) or []
    first = items[0] if items else {}
    price = _get(first, "price", {})
    if _get(price, "id"):
        row.stripe_price_id = price["id"]
    if _get(first, "quantity") is not None:
        row.billed_children = int(first["quantity"])
    meta = _get(sub, "metadata", {}) or {}
    price_meta = _get(price, "metadata", {}) or {}
    plan = _get(meta, "netcare_plan") or _get(price_meta, "netcare_plan")
    interval = _get(meta, "netcare_interval") or _get(_get(price, "recurring", {}), "interval")
    if plan in ("home", "center", "founding"):
        row.plan = plan
    if interval in catalog.INTERVALS:
        row.interval = interval
    # Newer Stripe API versions keep the period on each item.
    period_end = _get(first, "current_period_end") or _get(sub, "current_period_end")
    row.current_period_end = _ts(period_end) or row.current_period_end
    row.cancel_at_period_end = bool(_get(sub, "cancel_at_period_end", False) or _get(sub, "cancel_at"))
    row.canceled_at = _ts(_get(sub, "canceled_at"))
    if row.status == "active" and row.payment_failed_invoice_id:
        row.payment_failed_invoice_id = None
    db.commit()
    reset_founding_cache()


def _row_for(db: Session, customer: Optional[str], subscription: Optional[str]) -> Optional[ProviderSubscription]:
    """Our row, if this event is about our provider. Other providers share the
    Stripe account, so anything else is ignored."""
    row = db.query(ProviderSubscription).order_by(ProviderSubscription.created_at).first()
    if row is None:
        return None
    if subscription and row.stripe_subscription_id == subscription:
        return row
    if customer and row.stripe_customer_id == customer:
        return row
    return None


def handle_event(db: Session, event) -> Dict:
    """Apply one verified Stripe event. Safe to receive the same event twice."""
    event_type = _get(event, "type", "")
    obj = _get(_get(event, "data", {}), "object", {})

    if event_type == "checkout.session.completed":
        if _get(obj, "mode") != "subscription":
            return {"handled": False, "reason": "not a plan checkout"}
        row = db.query(ProviderSubscription).order_by(ProviderSubscription.created_at).first()
        if row is None or _get(obj, "client_reference_id") != str(row.id):
            return {"handled": False, "reason": "another provider"}
        row.stripe_customer_id = _get(obj, "customer") or row.stripe_customer_id
        sub_id = _get(obj, "subscription")
        if isinstance(sub_id, dict):
            sub_id = sub_id.get("id")
        row.stripe_subscription_id = sub_id or row.stripe_subscription_id
        meta = _get(obj, "metadata", {}) or {}
        row.plan = _get(meta, "netcare_plan", row.plan)
        row.interval = _get(meta, "netcare_interval", row.interval)
        row.status = "incomplete"
        db.commit()
        try:
            sync_subscription(db, row, _stripe().Subscription.retrieve(row.stripe_subscription_id))
        except Exception:
            logger.exception("Could not fetch the new plan subscription; waiting for its own event")
        return {"handled": True, "status": row.status}

    if event_type.startswith("customer.subscription."):
        customer = _get(obj, "customer")
        if isinstance(customer, dict):
            customer = customer.get("id")
        row = _row_for(db, customer, _get(obj, "id"))
        if row is None:
            return {"handled": False, "reason": "another provider"}
        if row.stripe_subscription_id and _get(obj, "id") != row.stripe_subscription_id and event_type != "customer.subscription.created":
            # An old subscription of ours ending must not overwrite the new one.
            return {"handled": False, "reason": "not the current subscription"}
        sync_subscription(db, row, obj)
        return {"handled": True, "status": row.status}

    if event_type in ("invoice.payment_failed", "invoice.paid"):
        row = _row_for(db, _get(obj, "customer"), _subscription_of_invoice(obj))
        if row is None:
            return {"handled": False, "reason": "another provider"}
        if event_type == "invoice.payment_failed":
            if row.payment_failed_invoice_id != _get(obj, "id"):
                row.payment_failed_invoice_id = _get(obj, "id")
                if row.status in ("active", "trialing", None):
                    row.status = "past_due"
                db.commit()
                notify_admins(db, "plan_payment_failed", {
                    "amount_due": f"${_get(obj, 'amount_due', 0) / 100:,.2f}",
                    "invoice_link": _get(obj, "hosted_invoice_url", "") or f"{settings.FRONTEND_URL.rstrip('/')}/settings",
                })
        else:
            if row.payment_failed_invoice_id:
                row.payment_failed_invoice_id = None
                if row.status in ("past_due", "unpaid"):
                    row.status = "active"
                db.commit()
        return {"handled": True, "status": row.status}

    return {"handled": False, "reason": "ignored event type"}


def _subscription_of_invoice(invoice) -> Optional[str]:
    sub = _get(invoice, "subscription")
    if not sub:
        # Newer API versions: invoice.parent.subscription_details.subscription
        sub = _get(_get(_get(invoice, "parent", {}), "subscription_details", {}), "subscription")
    if isinstance(sub, dict):
        sub = sub.get("id")
    return sub


# ============================================
# EMAILS AND DAILY UPKEEP
# ============================================

def admin_emails(db: Session) -> List[str]:
    rows = db.query(User.email).filter(User.role == "admin", User.is_active == True).all()  # noqa: E712
    return sorted({email for (email,) in rows if email})


def notify_admins(db: Session, key: str, context: Dict) -> int:
    from app.services.email_service import send_email

    base = {"settings_link": f"{settings.FRONTEND_URL.rstrip('/')}/settings"}
    sent = 0
    for email in admin_emails(db):
        result = send_email(db, email, key, {**base, **context})
        if result.status in ("sent", "logged"):
            sent += 1
    return sent


def sync_child_count(db: Session) -> Optional[Dict]:
    """Per-child plans bill for the children enrolled. Updated daily, with no
    proration: the new count applies from the next bill."""
    row = get_subscription(db)
    if not row.stripe_subscription_id or row.status not in ("active", "trialing", "past_due"):
        return None
    if not row.plan or catalog.plan_limits(row.plan)["per_extra_child"] is None:
        return None
    want = _quantity(db, row.plan)
    if row.billed_children == want:
        return None
    stripe = _stripe()
    current = stripe.Subscription.retrieve(row.stripe_subscription_id)
    items = _get(_get(current, "items", {}), "data", []) or []
    if not items:
        return None
    stripe.SubscriptionItem.modify(items[0]["id"], quantity=want, proration_behavior="none")
    old = row.billed_children
    row.billed_children = want
    db.commit()
    return {"from": old, "to": want}


def run_daily_upkeep(db: Session, now: Optional[datetime] = None) -> Dict:
    """Trial reminders and the per-child count. Safe to run many times a day."""
    out: Dict = {"enabled": is_configured(), "emails": [], "children": None}
    if not is_configured():
        return out
    now = now or datetime.utcnow()
    row = get_subscription(db, now)
    status = effective_status(row, now)
    context = {"trial_end_date": _fmt_date(row.trial_ends_at)}
    if status == "trialing" and not row.stripe_subscription_id:
        days = _days_left(row.trial_ends_at, now)
        if days is not None and days <= TRIAL_WARNING_DAYS and not row.trial_ending_notified_at:
            row.trial_ending_notified_at = now
            db.commit()
            notify_admins(db, "plan_trial_ending", {**context, "trial_days_left": str(days)})
            out["emails"].append("plan_trial_ending")
    elif status == "trial_ended" and not row.trial_ended_notified_at:
        row.trial_ended_notified_at = now
        db.commit()
        notify_admins(db, "plan_trial_ended", context)
        out["emails"].append("plan_trial_ended")
    try:
        out["children"] = sync_child_count(db)
    except Exception:
        logger.exception("Could not update the plan's child count")
    return out
