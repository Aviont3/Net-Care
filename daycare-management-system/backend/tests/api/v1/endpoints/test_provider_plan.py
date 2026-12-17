# Tests for the provider's own Net Care plan (#99): trial, Stripe checkout,
# webhooks, cancel, change plan, child-count sync and the price catalog.
# ============================================

import hashlib
import hmac
import json
import re
import time
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.child import Child
from app.models.enrollment_crm import EmailLog
from app.models.provider_plan import ProviderSubscription
from app.models.user import User
from app.services import plan_catalog, provider_plan

BASE = f"{settings.API_V1_PREFIX}/plan"
WEBHOOK = f"{settings.API_V1_PREFIX}/payment-webhooks/netcare-plan"
SECRET = "whsec_plan_secret"


# ---------- a fake Stripe ----------

class _List(dict):
    def __init__(self, items):
        super().__init__(data=items)

    def auto_paging_iter(self):
        return iter(self["data"])


class FakeStripe:
    """Just enough of the stripe module. Records every call."""

    def __init__(self):
        import stripe as real

        self.calls = []
        self.prices = {}
        self.founding = []
        self.subscription = None
        self.Webhook = real.Webhook
        self.SignatureVerificationError = real.SignatureVerificationError
        fake = self

        class Price:
            @staticmethod
            def list(lookup_keys, active, limit):
                key = lookup_keys[0]
                return _List([{"id": fake.prices[key]}] if key in fake.prices else [])

            @staticmethod
            def create(**params):
                fake.calls.append(("Price.create", params))
                fake.prices[params["lookup_key"]] = f"price_{len(fake.prices) + 1}"
                return {"id": fake.prices[params["lookup_key"]]}

        class Subscription:
            @staticmethod
            def search(query, limit):
                return _List(fake.founding)

            @staticmethod
            def retrieve(sub_id):
                return fake.subscription

            @staticmethod
            def modify(sub_id, **params):
                fake.calls.append(("Subscription.modify", params))
                sub = dict(fake.subscription)
                if "cancel_at_period_end" in params:
                    sub["cancel_at_period_end"] = params["cancel_at_period_end"]
                if "items" in params:
                    item = params["items"][0]
                    sub["items"] = {"data": [{"id": item["id"], "quantity": item["quantity"], "price": {"id": item["price"]},
                                              "current_period_end": 1900000000}]}
                    sub["metadata"] = params["metadata"]
                fake.subscription = sub
                return sub

        class SubscriptionItem:
            @staticmethod
            def modify(item_id, **params):
                fake.calls.append(("SubscriptionItem.modify", {"id": item_id, **params}))

        class Session:
            @staticmethod
            def create(**params):
                fake.calls.append(("checkout.Session.create", params))
                return {"id": "cs_plan_1", "url": "https://checkout.stripe.test/cs_plan_1"}

        class PortalSession:
            @staticmethod
            def create(**params):
                fake.calls.append(("portal.create", params))
                return {"url": "https://billing.stripe.test/p/1"}

        class Invoice:
            @staticmethod
            def list(customer, limit):
                return _List([{"id": "in_1", "number": "NC-0001", "created": 1765000000, "amount_due": 2900,
                               "amount_paid": 2900, "status": "paid", "hosted_invoice_url": "https://inv", "invoice_pdf": "https://pdf"}])

        self.Price = Price
        self.Subscription = Subscription
        self.SubscriptionItem = SubscriptionItem
        self.checkout = SimpleNamespace(Session=Session)
        self.billing_portal = SimpleNamespace(Session=PortalSession)
        self.Invoice = Invoice

    def last(self, name):
        return [p for n, p in self.calls if n == name][-1]


@pytest.fixture
def plan_on(monkeypatch):
    monkeypatch.setattr(settings, "NETCARE_STRIPE_SECRET_KEY", "sk_test_netcare")
    monkeypatch.setattr(settings, "NETCARE_STRIPE_WEBHOOK_SECRET", SECRET)
    fake = FakeStripe()
    monkeypatch.setattr(provider_plan, "_stripe", lambda: fake)
    provider_plan.reset_founding_cache()
    yield fake
    provider_plan.reset_founding_cache()


@pytest.fixture
def staff_headers(db):
    user = User(email="staff.plan@example.com", password_hash=get_password_hash("password123"),
                first_name="Staff", last_name="User", role="staff", is_active=True)
    db.add(user)
    db.commit()
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


def _children(db, n):
    for i in range(n):
        db.add(Child(first_name=f"Kid{i}", last_name="Plan", date_of_birth=date(2021, 1, 1),
                     enrollment_date=date(2024, 1, 1), is_active=True))
    db.commit()


def _signed(payload: dict, secret: str = SECRET):
    body = json.dumps(payload)
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={ts},v1={sig}", "Content-Type": "application/json"}


def _event(event_type, obj):
    return {"id": f"evt_{time.time_ns()}", "object": "event", "type": event_type, "data": {"object": obj}}


def _sub(status="trialing", plan="home", interval="month", sub_id="sub_1", customer="cus_1", quantity=1, **extra):
    return {
        "id": sub_id, "object": "subscription", "customer": customer, "status": status,
        "cancel_at_period_end": False, "canceled_at": None,
        "metadata": {"netcare_plan": plan, "netcare_interval": interval},
        "items": {"data": [{"id": "si_1", "quantity": quantity, "price": {"id": "price_x", "recurring": {"interval": interval}},
                            "current_period_end": 1900000000}]},
        **extra,
    }


def _subscribe(client, db, fake, plan="home", status="active", quantity=1):
    """Run a plan all the way through checkout and its webhook."""
    row = provider_plan.get_subscription(db)
    fake.subscription = _sub(status=status, plan=plan, quantity=quantity)
    body, headers = _signed(_event("checkout.session.completed", {
        "id": "cs_plan_1", "object": "checkout.session", "mode": "subscription", "customer": "cus_1",
        "subscription": "sub_1", "client_reference_id": str(row.id), "metadata": {"netcare_plan": plan, "netcare_interval": "month"},
    }))
    resp = client.post(WEBHOOK, content=body, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["handled"] is True
    db.refresh(row)
    return row


# ---------- off by default ----------

class TestOff:
    def test_status_disabled_without_keys(self, client, admin_headers):
        assert client.get(BASE, headers=admin_headers).json() == {"enabled": False}

    def test_actions_503_without_keys(self, client, admin_headers):
        assert client.post(f"{BASE}/checkout", json={"plan": "home"}, headers=admin_headers).status_code == 503
        assert client.post(f"{BASE}/cancel", headers=admin_headers).status_code == 503

    def test_webhook_503_without_keys(self, client):
        assert client.post(WEBHOOK, content=b"{}").status_code == 503

    def test_upkeep_does_nothing(self, db):
        assert provider_plan.run_daily_upkeep(db)["enabled"] is False
        assert db.query(ProviderSubscription).count() == 0


# ---------- access ----------

class TestAccess:
    def test_staff_cannot_see_or_change_the_plan(self, client, staff_headers, plan_on):
        assert client.get(BASE, headers=staff_headers).status_code == 403
        assert client.post(f"{BASE}/cancel", headers=staff_headers).status_code == 403

    def test_signed_out_is_401(self, client, plan_on):
        assert client.get(BASE).status_code in (401, 403)


# ---------- trial ----------

class TestTrial:
    def test_trial_starts_on_first_look(self, client, admin_headers, plan_on):
        data = client.get(BASE, headers=admin_headers).json()
        assert data["enabled"] is True
        assert data["status"] == "trialing"
        assert data["trial_days_left"] == 30
        assert data["banner"] is None  # no nagging until the last week
        assert data["has_plan"] is False

    def test_banner_in_last_week_then_ended(self, db, plan_on):
        now = datetime.utcnow()
        provider_plan.get_subscription(db, now)
        late = provider_plan.status_payload(db, now + timedelta(days=25))
        assert late["banner"]["text"].startswith("Your free trial ends in 5 days")
        ended = provider_plan.status_payload(db, now + timedelta(days=31))
        assert ended["status"] == "trial_ended"
        assert ended["banner"]["tone"] == "warning"

    def test_trial_emails_sent_once(self, db, test_admin, plan_on):
        now = datetime.utcnow()
        provider_plan.get_subscription(db, now)
        assert provider_plan.run_daily_upkeep(db, now)["emails"] == []
        assert provider_plan.run_daily_upkeep(db, now + timedelta(days=28))["emails"] == ["plan_trial_ending"]
        assert provider_plan.run_daily_upkeep(db, now + timedelta(days=28, hours=5))["emails"] == []
        assert provider_plan.run_daily_upkeep(db, now + timedelta(days=31))["emails"] == ["plan_trial_ended"]
        assert provider_plan.run_daily_upkeep(db, now + timedelta(days=32))["emails"] == []
        logs = db.query(EmailLog).filter(EmailLog.to_email == test_admin.email).all()
        assert sorted(l.template_key for l in logs) == ["plan_trial_ended", "plan_trial_ending"]


# ---------- checkout ----------

class TestCheckout:
    def test_home_checkout_keeps_trial_days(self, client, admin_headers, plan_on):
        resp = client.post(f"{BASE}/checkout", json={"plan": "home", "interval": "month"}, headers=admin_headers)
        assert resp.status_code == 200, resp.text
        assert resp.json()["url"].startswith("https://checkout.stripe.test/")
        params = plan_on.last("checkout.Session.create")
        assert params["mode"] == "subscription"
        assert params["line_items"][0]["quantity"] == 1
        assert params["customer_email"] == "admin@example.com"
        assert "trial_end" in params["subscription_data"]
        assert params["subscription_data"]["metadata"]["netcare_plan"] == "home"
        price = plan_on.last("Price.create")
        assert price["unit_amount"] == 2900 and price["recurring"] == {"interval": "month"}

    def test_center_checkout_is_tiered_per_child(self, client, admin_headers, db, plan_on):
        _children(db, 45)
        resp = client.post(f"{BASE}/checkout", json={"plan": "center", "interval": "year"}, headers=admin_headers)
        assert resp.status_code == 200
        assert plan_on.last("checkout.Session.create")["line_items"][0]["quantity"] == 45
        price = plan_on.last("Price.create")
        assert price["tiers"] == [
            {"up_to": 40, "flat_amount": 79000, "unit_amount": 0},
            {"up_to": "inf", "unit_amount": 1500},
        ]

    def test_price_reused_by_lookup_key(self, client, admin_headers, plan_on):
        client.post(f"{BASE}/checkout", json={"plan": "home"}, headers=admin_headers)
        client.post(f"{BASE}/checkout", json={"plan": "home"}, headers=admin_headers)
        assert len([c for c in plan_on.calls if c[0] == "Price.create"]) == 1

    def test_no_trial_end_when_trial_almost_over(self, client, admin_headers, db, plan_on):
        row = provider_plan.get_subscription(db)
        row.trial_ends_at = datetime.utcnow() + timedelta(hours=10)
        db.commit()
        client.post(f"{BASE}/checkout", json={"plan": "home"}, headers=admin_headers)
        assert "trial_end" not in plan_on.last("checkout.Session.create")["subscription_data"]

    def test_founding_offer_until_full(self, client, admin_headers, plan_on):
        data = client.get(BASE, headers=admin_headers).json()
        assert data["founding"]["spots_left"] == 25
        assert data["options"][0]["plan"] == "founding" and data["options"][0]["price"] == 19.0
        assert client.post(f"{BASE}/checkout", json={"plan": "founding"}, headers=admin_headers).status_code == 200

        plan_on.founding = [{"status": "active"}] * 24 + [{"status": "canceled"}] * 3
        provider_plan.reset_founding_cache()
        assert client.get(BASE, headers=admin_headers).json()["founding"]["spots_left"] == 1

        plan_on.founding = [{"status": "active"}] * 25
        provider_plan.reset_founding_cache()
        data = client.get(BASE, headers=admin_headers).json()
        assert data["founding"]["spots_left"] == 0
        assert all(o["plan"] != "founding" for o in data["options"])
        resp = client.post(f"{BASE}/checkout", json={"plan": "founding"}, headers=admin_headers)
        assert resp.status_code == 409

    def test_founding_yearly_not_offered(self, client, admin_headers, plan_on):
        assert client.post(f"{BASE}/checkout", json={"plan": "founding", "interval": "year"}, headers=admin_headers).status_code == 409

    def test_second_checkout_refused_once_subscribed(self, client, admin_headers, db, plan_on):
        _subscribe(client, db, plan_on)
        assert client.post(f"{BASE}/checkout", json={"plan": "home"}, headers=admin_headers).status_code == 409


# ---------- webhooks ----------

class TestWebhook:
    def test_bad_signature_rejected(self, client, plan_on):
        body, headers = _signed(_event("customer.subscription.updated", _sub()), secret="whsec_wrong")
        assert client.post(WEBHOOK, content=body, headers=headers).status_code == 400

    def test_checkout_completed_saves_subscription(self, client, admin_headers, db, plan_on):
        row = _subscribe(client, db, plan_on, status="trialing")
        assert row.stripe_customer_id == "cus_1" and row.stripe_subscription_id == "sub_1"
        assert row.status == "trialing" and row.plan == "home"
        data = client.get(BASE, headers=admin_headers).json()
        assert data["has_plan"] is True and data["plan_name"] == "Home"
        assert data["current_period_end"].startswith("2030-")

    def test_other_providers_events_ignored(self, client, db, plan_on):
        provider_plan.get_subscription(db)
        body, headers = _signed(_event("checkout.session.completed", {
            "mode": "subscription", "client_reference_id": "someone-else", "customer": "cus_x", "subscription": "sub_x"}))
        assert client.post(WEBHOOK, content=body, headers=headers).json()["handled"] is False
        body, headers = _signed(_event("customer.subscription.updated", _sub(sub_id="sub_x", customer="cus_x")))
        assert client.post(WEBHOOK, content=body, headers=headers).json()["handled"] is False
        assert provider_plan.get_subscription(db).stripe_subscription_id is None

    def test_payment_failed_then_paid(self, client, admin_headers, db, test_admin, plan_on):
        row = _subscribe(client, db, plan_on)
        failed = {"id": "in_9", "customer": "cus_1", "subscription": "sub_1", "amount_due": 2900, "hosted_invoice_url": "https://inv/9"}
        for _ in range(2):  # Stripe retries: one email only
            body, headers = _signed(_event("invoice.payment_failed", failed))
            assert client.post(WEBHOOK, content=body, headers=headers).json()["status"] == "past_due"
        assert db.query(EmailLog).filter(EmailLog.template_key == "plan_payment_failed").count() == 1
        data = client.get(BASE, headers=admin_headers).json()
        assert data["banner"]["text"].startswith("Your last Net Care payment")

        body, headers = _signed(_event("invoice.paid", {**failed, "parent": None}))
        assert client.post(WEBHOOK, content=body, headers=headers).json()["status"] == "active"
        db.refresh(row)
        assert row.payment_failed_invoice_id is None

    def test_invoice_subscription_in_new_api_shape(self, client, db, plan_on):
        _subscribe(client, db, plan_on)
        inv = {"id": "in_10", "customer": "cus_other", "amount_due": 100,
               "parent": {"subscription_details": {"subscription": "sub_1"}}}
        body, headers = _signed(_event("invoice.payment_failed", inv))
        assert client.post(WEBHOOK, content=body, headers=headers).json()["handled"] is True

    def test_subscription_deleted_ends_plan(self, client, admin_headers, db, plan_on):
        _subscribe(client, db, plan_on)
        body, headers = _signed(_event("customer.subscription.deleted", _sub(status="canceled", canceled_at=1800000000)))
        client.post(WEBHOOK, content=body, headers=headers)
        data = client.get(BASE, headers=admin_headers).json()
        assert data["status"] == "canceled" and data["has_plan"] is False
        assert "export your data" in data["banner"]["text"]
        # They can come back, without a second free trial.
        client.post(f"{BASE}/checkout", json={"plan": "home"}, headers=admin_headers)
        params = plan_on.last("checkout.Session.create")
        assert params["customer"] == "cus_1"
        assert "trial_end" not in params["subscription_data"]


# ---------- cancel, change, portal, invoices ----------

class TestManage:
    def test_cancel_and_undo(self, client, admin_headers, db, plan_on):
        _subscribe(client, db, plan_on)
        data = client.post(f"{BASE}/cancel", headers=admin_headers).json()
        assert data["cancel_at_period_end"] is True and data["has_plan"] is True
        assert plan_on.last("Subscription.modify") == {"cancel_at_period_end": True}
        data = client.post(f"{BASE}/resume", headers=admin_headers).json()
        assert data["cancel_at_period_end"] is False

    def test_cancel_without_a_plan_is_409(self, client, admin_headers, plan_on):
        assert client.post(f"{BASE}/cancel", headers=admin_headers).status_code == 409

    def test_change_home_to_center(self, client, admin_headers, db, plan_on):
        _children(db, 42)
        _subscribe(client, db, plan_on)
        data = client.post(f"{BASE}/change", json={"plan": "center", "interval": "month"}, headers=admin_headers).json()
        assert data["plan"] == "center"
        params = plan_on.last("Subscription.modify")
        assert params["items"][0]["quantity"] == 42 and params["items"][0]["id"] == "si_1"
        assert params["proration_behavior"] == "create_prorations"

    def test_portal_and_invoices(self, client, admin_headers, db, plan_on):
        assert client.post(f"{BASE}/portal", headers=admin_headers).status_code == 409
        assert client.get(f"{BASE}/invoices", headers=admin_headers).json() == {"invoices": []}
        _subscribe(client, db, plan_on)
        assert client.post(f"{BASE}/portal", headers=admin_headers).json()["url"].startswith("https://billing.stripe.test")
        assert plan_on.last("portal.create")["return_url"].endswith("/settings")
        invoices = client.get(f"{BASE}/invoices", headers=admin_headers).json()["invoices"]
        assert invoices[0]["number"] == "NC-0001" and invoices[0]["amount_paid"] == 29.0


# ---------- child count ----------

class TestChildCount:
    def test_home_over_limit_warns_only(self, client, admin_headers, db, plan_on):
        _children(db, 18)
        _subscribe(client, db, plan_on)
        data = client.get(BASE, headers=admin_headers).json()
        assert "covers up to 16" in data["warning"]
        assert provider_plan.sync_child_count(db) is None  # home is flat

    def test_center_count_synced_without_proration(self, client, db, plan_on):
        _children(db, 41)
        _subscribe(client, db, plan_on, plan="center", quantity=41)
        assert provider_plan.sync_child_count(db) is None
        _children(db, 3)
        assert provider_plan.sync_child_count(db) == {"from": 41, "to": 44}
        assert plan_on.last("SubscriptionItem.modify") == {"id": "si_1", "quantity": 44, "proration_behavior": "none"}

    def test_estimate(self):
        assert plan_catalog.estimate("center", "month", 45) == Decimal("86.5")
        assert plan_catalog.estimate("center", "month", 10) == Decimal("79")
        assert plan_catalog.estimate("home", "year", 20) == Decimal("290")


# ---------- prices match the public pricing page ----------

def test_catalog_matches_pricing_page():
    ts = (Path(__file__).resolve().parents[5] / "frontend" / "src" / "config" / "pricing.ts").read_text()

    def num(pattern):
        m = re.search(pattern, ts, re.S)
        assert m, pattern
        return Decimal(m.group(1))

    assert num(r"TRIAL_DAYS = (\d+)") == plan_catalog.TRIAL_DAYS
    assert num(r"YEARLY_MONTHS_CHARGED = (\d+)") == plan_catalog.YEARLY_MONTHS_CHARGED
    assert num(r"FOUNDING_OFFER = \{.*?spots: (\d+)") == plan_catalog.FOUNDING_OFFER["spots"]
    assert num(r"FOUNDING_OFFER = \{.*?monthly: ([\d.]+)") == plan_catalog.FOUNDING_OFFER["monthly"]
    for plan_id, plan in plan_catalog.PLANS.items():
        block = re.search(r"\n    id: '%s',.*?\n  \}," % plan_id, ts, re.S).group(0)
        assert Decimal(re.search(r"monthly: ([\d.]+)", block).group(1)) == plan["monthly"]
        assert int(re.search(r"includedChildren: (\d+)", block).group(1)) == plan["included_children"]
        extra = re.search(r"perExtraChild: ([\d.]+|null)", block).group(1)
        assert (None if extra == "null" else Decimal(extra)) == plan["per_extra_child"]
