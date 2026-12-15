# Tests for the rest of billing (#40): discounts, subsidies, payments,
# late fees, emails, the daily job, the parent view and Stripe.
# ============================================

import hashlib
import hmac
import json
import time
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.billing import BillingSettings, ChildSubsidy, Invoice, Payment, TuitionPlan
from app.models.child import Child, ChildParent, Parent
from app.models.enrollment_crm import EmailLog
from app.models.user import User
from app.services import stripe_payments
from app.services.billing import apply_late_fees, get_billing_settings, run_daily_billing

BASE = f"{settings.API_V1_PREFIX}/billing"
PARENT = f"{settings.API_V1_PREFIX}/parent/billing"
WEBHOOK = f"{settings.API_V1_PREFIX}/payment-webhooks/stripe"
DEC = {"year": 2026, "month": 12}


def _child(db, first, last="Johnson"):
    child = Child(first_name=first, last_name=last, date_of_birth=date(2021, 3, 1),
                  enrollment_date=date(2024, 1, 10), is_active=True)
    db.add(child)
    db.commit()
    return child


def _link(db, child, parent, primary=True):
    db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type="mother", is_primary=primary))
    db.commit()


def _monthly(db, child, amount):
    db.add(TuitionPlan(child_id=child.id, name="Tuition", amount=Decimal(amount), frequency="monthly",
                       start_date=date(2026, 9, 1), is_active=True))
    db.commit()


def _policy(db, **fields):
    row = get_billing_settings(db)
    for k, v in fields.items():
        setattr(row, k, v)
    db.commit()
    return row


def _generate(client, headers, **extra):
    resp = client.post(f"{BASE}/invoices/generate", headers=headers, json={**DEC, **extra})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _invoice(client, headers, invoice_id):
    return client.get(f"{BASE}/invoices/{invoice_id}", headers=headers).json()


@pytest.fixture
def one_invoice(client, admin_headers, db, test_child_with_parent):
    _monthly(db, test_child_with_parent, "800")
    body = _generate(client, admin_headers, due_date="2026-12-05")
    return body["created"][0]["invoice_id"]


@pytest.fixture
def parent_login(db, test_parent):
    user = User(email="jane.portal@example.com", password_hash=get_password_hash("password123"),
                first_name="Jane", last_name="Johnson", role="parent", is_active=True)
    db.add(user)
    db.commit()
    test_parent.user_id = user.id
    db.commit()
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


# ---------- discounts and subsidies ----------

class TestDiscountsAndSubsidies:
    def test_sibling_percent_discount_on_second_child(self, client, admin_headers, db, test_child_with_parent, test_parent):
        sibling = _child(db, "Liam")
        _link(db, sibling, test_parent)
        _monthly(db, test_child_with_parent, "1000")
        _monthly(db, sibling, "800")
        _policy(db, sibling_discount_enabled=True, sibling_discount_type="percent", sibling_discount_amount=Decimal("10"))
        family = _generate(client, admin_headers)["created"][0]
        invoice = _invoice(client, admin_headers, family["invoice_id"])
        discounts = [li for li in invoice["line_items"] if li["item_type"] == "discount"]
        assert len(discounts) == 1
        assert Decimal(discounts[0]["amount"]) == Decimal("-80.00")
        assert "Liam" in discounts[0]["description"]
        assert Decimal(invoice["subtotal"]) == Decimal("1800.00")
        assert Decimal(invoice["total"]) == Decimal("1720.00")

    def test_no_discount_for_only_child(self, client, admin_headers, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "1000")
        _policy(db, sibling_discount_enabled=True, sibling_discount_type="flat", sibling_discount_amount=Decimal("50"))
        family = _generate(client, admin_headers)["created"][0]
        assert Decimal(family["total"]) == Decimal("1000.00")

    def test_fixed_subsidy_reduces_family_share(self, client, admin_headers, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "1000")
        resp = client.post(f"{BASE}/subsidies", headers=admin_headers, json={
            "child_id": str(test_child_with_parent.id), "agency_name": "Illinois CCAP",
            "case_number": "A-123", "amount": "650", "start_date": "2026-10-01"})
        assert resp.status_code == 201, resp.text
        family = _generate(client, admin_headers)["created"][0]
        assert Decimal(family["total"]) == Decimal("350.00")
        report = client.get(f"{BASE}/subsidies/report?year=2026&month=12", headers=admin_headers).json()
        assert report[0]["agency_name"] == "Illinois CCAP"
        assert Decimal(report[0]["total"]) == Decimal("650.00")

    def test_subsidy_never_goes_below_zero_and_marks_paid(self, client, admin_headers, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "500")
        db.add(ChildSubsidy(child_id=test_child_with_parent.id, agency_name="CCAP", amount_type="fixed",
                            amount=Decimal("900"), start_date=date(2026, 1, 1), is_active=True))
        db.commit()
        family = _generate(client, admin_headers)["created"][0]
        invoice = _invoice(client, admin_headers, family["invoice_id"])
        assert Decimal(invoice["total"]) == Decimal("0.00")
        assert invoice["status"] == "paid"

    def test_percent_subsidy_and_expired_subsidy(self, client, admin_headers, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "1000")
        db.add(ChildSubsidy(child_id=test_child_with_parent.id, agency_name="Voucher", amount_type="percent",
                            amount=Decimal("25"), start_date=date(2026, 1, 1), is_active=True))
        db.add(ChildSubsidy(child_id=test_child_with_parent.id, agency_name="Old", amount_type="fixed",
                            amount=Decimal("100"), start_date=date(2025, 1, 1), end_date=date(2026, 6, 30), is_active=True))
        db.commit()
        assert Decimal(_generate(client, admin_headers)["created"][0]["total"]) == Decimal("750.00")

    def test_subsidy_crud_and_validation(self, client, admin_headers, test_child):
        bad = client.post(f"{BASE}/subsidies", headers=admin_headers, json={
            "child_id": str(test_child.id), "agency_name": "X", "amount_type": "percent",
            "amount": "150", "start_date": "2026-01-01"})
        assert bad.status_code == 422
        created = client.post(f"{BASE}/subsidies", headers=admin_headers, json={
            "child_id": str(test_child.id), "agency_name": "CCAP", "amount": "100", "start_date": "2026-01-01"}).json()
        updated = client.put(f"{BASE}/subsidies/{created['id']}", headers=admin_headers, json={"amount": "120"})
        assert Decimal(updated.json()["amount"]) == Decimal("120.00")
        assert client.delete(f"{BASE}/subsidies/{created['id']}", headers=admin_headers).json()["is_active"] is False
        assert client.get(f"{BASE}/subsidies", headers=admin_headers).json() == []


# ---------- payments ----------

class TestPayments:
    def test_partial_then_full_payment(self, client, admin_headers, one_invoice):
        resp = client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                           json={"amount": "300", "method": "check", "reference": "1042"})
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["status"] == "open"
        assert Decimal(body["balance_due"]) == Decimal("500.00")
        assert body["payments"][0]["reference"] == "1042"
        done = client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                           json={"amount": "500", "method": "cash"}).json()
        assert done["status"] == "paid"
        assert Decimal(done["amount_paid"]) == Decimal("800.00")

    def test_overpayment_refused(self, client, admin_headers, one_invoice):
        resp = client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                           json={"amount": "900", "method": "cash"})
        assert resp.status_code == 400
        assert "balance" in resp.json()["detail"]

    def test_receipt_email_logged(self, client, admin_headers, db, one_invoice):
        client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers, json={"amount": "100", "method": "cash"})
        log = db.query(EmailLog).filter(EmailLog.template_key == "payment_receipt").one()
        assert log.to_email == "jane.johnson@example.com"
        assert "$100.00" in log.subject

    def test_void_payment_reopens_invoice(self, client, admin_headers, one_invoice):
        paid = client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                           json={"amount": "800", "method": "check", "send_receipt": False}).json()
        payment_id = paid["payments"][0]["id"]
        voided = client.post(f"{BASE}/payments/{payment_id}/void", headers=admin_headers, json={"reason": "bounced"})
        assert voided.status_code == 200
        assert voided.json()["status"] == "void"
        invoice = _invoice(client, admin_headers, one_invoice)
        assert invoice["status"] == "open" and Decimal(invoice["balance_due"]) == Decimal("800.00")
        assert client.post(f"{BASE}/payments/{payment_id}/void", headers=admin_headers, json={}).status_code == 400

    def test_cannot_void_invoice_with_payment(self, client, admin_headers, one_invoice):
        client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers, json={"amount": "10", "method": "cash"})
        assert client.post(f"{BASE}/invoices/{one_invoice}/void", headers=admin_headers, json={}).status_code == 400

    def test_list_payments_and_summary(self, client, admin_headers, one_invoice):
        client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                    json={"amount": "200", "method": "cash", "paid_on": date.today().isoformat()})
        payments = client.get(f"{BASE}/payments", headers=admin_headers).json()
        assert len(payments) == 1 and payments[0]["invoice_number"] == "INV-202612-0001"
        summary = client.get(f"{BASE}/summary", headers=admin_headers).json()
        assert Decimal(summary["outstanding"]) == Decimal("600.00")
        assert Decimal(summary["collected_this_month"]) == Decimal("200.00")
        assert summary["online_payments_configured"] is False

    def test_add_fee_and_credit(self, client, admin_headers, one_invoice):
        fee = client.post(f"{BASE}/invoices/{one_invoice}/line-items", headers=admin_headers,
                          json={"item_type": "fee", "description": "Registration fee", "amount": "75"})
        assert fee.status_code == 201
        assert Decimal(fee.json()["total"]) == Decimal("875.00")
        credit = client.post(f"{BASE}/invoices/{one_invoice}/line-items", headers=admin_headers,
                             json={"item_type": "credit", "description": "Closed for snow day", "amount": "40"}).json()
        assert Decimal(credit["total"]) == Decimal("835.00")

    def test_staff_cannot_record_payments(self, client, auth_headers, one_invoice):
        resp = client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=auth_headers,
                           json={"amount": "10", "method": "cash"})
        assert resp.status_code == 403


# ---------- late fees ----------

class TestLateFees:
    def test_late_fee_once_after_grace(self, client, admin_headers, db, one_invoice):
        _policy(db, late_fee_enabled=True, late_fee_type="flat", late_fee_amount=Decimal("25"), late_fee_grace_days=3)
        # due 2026-12-05: not late on the 8th, late on the 9th
        assert apply_late_fees(db, date(2026, 12, 8))["applied"] == []
        first = apply_late_fees(db, date(2026, 12, 9))
        assert len(first["applied"]) == 1 and Decimal(first["total_fees"]) == Decimal("25.00")
        assert apply_late_fees(db, date(2026, 12, 20))["applied"] == []
        invoice = _invoice(client, admin_headers, one_invoice)
        assert Decimal(invoice["total"]) == Decimal("825.00")
        assert invoice["line_items"][-1]["item_type"] == "late_fee"

    def test_waive_late_fee(self, client, admin_headers, db, one_invoice):
        _policy(db, late_fee_enabled=True, late_fee_amount=Decimal("25"), late_fee_grace_days=0)
        apply_late_fees(db, date(2026, 12, 6))
        waived = client.post(f"{BASE}/invoices/{one_invoice}/waive-late-fee", headers=admin_headers)
        assert waived.status_code == 200, waived.text
        assert Decimal(waived.json()["total"]) == Decimal("800.00")
        assert apply_late_fees(db, date(2026, 12, 20))["applied"] == []
        assert client.post(f"{BASE}/invoices/{one_invoice}/waive-late-fee", headers=admin_headers).status_code == 400

    def test_percent_late_fee_on_balance(self, client, admin_headers, db, one_invoice):
        client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                    json={"amount": "400", "method": "cash", "send_receipt": False})
        _policy(db, late_fee_enabled=True, late_fee_type="percent", late_fee_amount=Decimal("5"), late_fee_grace_days=0)
        result = apply_late_fees(db, date(2026, 12, 6))
        assert Decimal(result["applied"][0]["fee"]) == Decimal("20.00")

    def test_paid_invoice_gets_no_fee_and_disabled_does_nothing(self, client, admin_headers, db, one_invoice):
        assert apply_late_fees(db, date(2027, 1, 30))["enabled"] is False
        client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                    json={"amount": "800", "method": "cash", "send_receipt": False})
        _policy(db, late_fee_enabled=True, late_fee_amount=Decimal("25"))
        assert apply_late_fees(db, date(2027, 1, 30))["applied"] == []

    def test_endpoint_dry_run(self, client, admin_headers, db, one_invoice):
        _policy(db, late_fee_enabled=True, late_fee_amount=Decimal("25"), late_fee_grace_days=0)
        body = client.post(f"{BASE}/late-fees/apply", headers=admin_headers, json={"dry_run": True}).json()
        assert body["dry_run"] is True and len(body["applied"]) == 1
        assert Decimal(_invoice(client, admin_headers, one_invoice)["total"]) == Decimal("800.00")


# ---------- settings, emails, daily job ----------

class TestPolicyAndAutomation:
    def test_settings_defaults_and_update(self, client, admin_headers, auth_headers):
        got = client.get(f"{BASE}/settings", headers=admin_headers).json()
        assert got["late_fee_enabled"] is False and got["online_payments_configured"] is False
        put = client.put(f"{BASE}/settings", headers=admin_headers, json={
            "late_fee_enabled": True, "late_fee_amount": "15", "auto_generate_day": 3})
        assert put.status_code == 200 and put.json()["auto_generate_day"] == 3
        assert client.put(f"{BASE}/settings", headers=admin_headers,
                          json={"auto_generate_day": 31}).status_code == 422
        assert client.put(f"{BASE}/settings", headers=admin_headers,
                          json={"sibling_discount_type": "percent", "sibling_discount_amount": "150"}).status_code == 422
        assert client.get(f"{BASE}/settings", headers=auth_headers).status_code == 403

    def test_generate_and_send(self, client, admin_headers, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "800")
        body = _generate(client, admin_headers, send=True)
        assert body["emails_sent"] == 1
        log = db.query(EmailLog).filter(EmailLog.template_key == "invoice_issued").one()
        assert "INV-202612-0001" in log.subject
        assert _invoice(client, admin_headers, body["created"][0]["invoice_id"])["sent_at"] is not None

    def test_send_unsent(self, client, admin_headers, db, one_invoice):
        result = client.post(f"{BASE}/invoices/send-unsent", headers=admin_headers).json()
        assert result == {"sent": 1, "skipped": 0, "failed": 0}
        assert client.post(f"{BASE}/invoices/send-unsent", headers=admin_headers).json()["sent"] == 0

    def test_due_date_defaults_from_policy(self, client, admin_headers, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "800")
        _policy(db, invoice_due_days=10)
        family = _generate(client, admin_headers)["created"][0]
        due = date.fromisoformat(_invoice(client, admin_headers, family["invoice_id"])["due_date"])
        assert due >= date.today() + timedelta(days=10) or due == date(2026, 12, 1)

    def test_daily_job_bills_once_on_billing_day(self, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "800")
        _policy(db, auto_generate_enabled=True, auto_generate_day=1, invoice_due_days=7)
        first = run_daily_billing(db, date(2026, 12, 1))
        assert len(first["generated"]["created"]) == 1
        assert first["emails_sent"] == 1
        assert run_daily_billing(db, date(2026, 12, 2))["generated"] is None
        invoice = db.query(Invoice).one()
        assert invoice.due_date == date(2026, 12, 8)
        # a voided invoice is not re-created by later daily runs
        invoice.status = "void"
        db.commit()
        assert run_daily_billing(db, date(2026, 12, 3))["generated"] is None

    def test_daily_job_catches_up_missed_day(self, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "800")
        _policy(db, auto_generate_enabled=True, auto_generate_day=1, auto_send_invoices=False)
        assert len(run_daily_billing(db, date(2026, 12, 4))["generated"]["created"]) == 1

    def test_daily_job_off_by_default(self, db, test_child_with_parent):
        _monthly(db, test_child_with_parent, "800")
        assert run_daily_billing(db, date(2026, 12, 1))["generated"] is None


# ---------- parent view ----------

class TestParentBilling:
    def test_parent_sees_own_invoices_and_payments(self, client, admin_headers, parent_login, one_invoice):
        client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                    json={"amount": "100", "method": "cash", "send_receipt": False})
        invoices = client.get(f"{PARENT}/invoices", headers=parent_login)
        assert invoices.status_code == 200
        assert [i["id"] for i in invoices.json()] == [one_invoice]
        assert Decimal(invoices.json()[0]["balance_due"]) == Decimal("700.00")
        payments = client.get(f"{PARENT}/payments", headers=parent_login).json()
        assert len(payments) == 1
        assert client.get(f"{PARENT}/invoices/{one_invoice}", headers=parent_login).status_code == 200

    def test_parent_cannot_see_other_family(self, client, admin_headers, db, parent_login, one_invoice):
        other_parent = Parent(first_name="Sam", last_name="Lee", email="sam@example.com", phone_primary="1")
        db.add(other_parent)
        db.commit()
        kid = _child(db, "Ava", "Lee")
        _link(db, kid, other_parent)
        _monthly(db, kid, "500")
        db.query(Invoice).delete()
        db.commit()
        body = _generate(client, admin_headers)
        other_id = next(c["invoice_id"] for c in body["created"] if c["family"] == "Sam Lee")
        assert client.get(f"{PARENT}/invoices/{other_id}", headers=parent_login).status_code == 404
        assert client.post(f"{PARENT}/invoices/{other_id}/checkout", headers=parent_login).status_code == 404
        assert all(i["family_name"] != "Sam Lee" for i in client.get(f"{PARENT}/invoices", headers=parent_login).json())

    def test_void_invoices_hidden(self, client, admin_headers, parent_login, one_invoice):
        client.post(f"{BASE}/invoices/{one_invoice}/void", headers=admin_headers, json={})
        assert client.get(f"{PARENT}/invoices", headers=parent_login).json() == []

    def test_staff_cannot_use_parent_billing(self, client, auth_headers):
        assert client.get(f"{PARENT}/invoices", headers=auth_headers).status_code == 403

    def test_checkout_without_keys_is_503(self, client, parent_login, one_invoice):
        assert client.get(f"{PARENT}/config", headers=parent_login).json()["online_payments"] is False
        resp = client.post(f"{PARENT}/invoices/{one_invoice}/checkout", headers=parent_login)
        assert resp.status_code == 503


# ---------- Stripe ----------

SECRET = "whsec_test_secret"


@pytest.fixture
def stripe_on(monkeypatch):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", SECRET)


def _signed(payload: dict, secret: str = SECRET):
    body = json.dumps(payload)
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={ts},v1={sig}", "Content-Type": "application/json"}


def _event(event_type, invoice_id, session_id="cs_test_1", amount=80000, payment_status="paid"):
    return {
        "id": f"evt_{uuid.uuid4().hex}",
        "object": "event",
        "type": event_type,
        "data": {"object": {
            "id": session_id, "object": "checkout.session", "amount_total": amount,
            "payment_status": payment_status, "payment_intent": "pi_test_1",
            "payment_method_types": ["card", "us_bank_account"],
            "metadata": {"invoice_id": invoice_id},
        }},
    }


class TestStripe:
    def test_webhook_off_without_keys(self, client):
        assert client.post(WEBHOOK, content=b"{}").status_code == 503

    def test_bad_signature_rejected(self, client, stripe_on, one_invoice):
        body, headers = _signed(_event("checkout.session.completed", one_invoice), secret="whsec_wrong")
        assert client.post(WEBHOOK, content=body, headers=headers).status_code == 400

    def test_card_payment_marks_invoice_paid_once(self, client, admin_headers, db, stripe_on, one_invoice):
        body, headers = _signed(_event("checkout.session.completed", one_invoice))
        resp = client.post(WEBHOOK, content=body, headers=headers)
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "succeeded"
        again = client.post(WEBHOOK, content=body, headers=headers)
        assert again.status_code == 200
        invoice = _invoice(client, admin_headers, one_invoice)
        assert invoice["status"] == "paid"
        assert len(invoice["payments"]) == 1
        assert invoice["payments"][0]["method"] == "card" and invoice["payments"][0]["source"] == "stripe"
        assert db.query(EmailLog).filter(EmailLog.template_key == "payment_receipt").count() == 1

    def test_ach_pending_then_succeeds(self, client, admin_headers, stripe_on, one_invoice):
        body, headers = _signed(_event("checkout.session.completed", one_invoice, payment_status="unpaid"))
        assert client.post(WEBHOOK, content=body, headers=headers).json()["status"] == "pending"
        invoice = _invoice(client, admin_headers, one_invoice)
        assert invoice["status"] == "open" and invoice["payments"][0]["method"] == "ach"
        summary = client.get(f"{BASE}/summary", headers=admin_headers).json()
        assert Decimal(summary["pending_amount"]) == Decimal("800.00")
        body, headers = _signed(_event("checkout.session.async_payment_succeeded", one_invoice))
        assert client.post(WEBHOOK, content=body, headers=headers).json()["status"] == "succeeded"
        assert _invoice(client, admin_headers, one_invoice)["status"] == "paid"

    def test_ach_failure(self, client, admin_headers, stripe_on, one_invoice):
        body, headers = _signed(_event("checkout.session.completed", one_invoice, payment_status="unpaid"))
        client.post(WEBHOOK, content=body, headers=headers)
        body, headers = _signed(_event("checkout.session.async_payment_failed", one_invoice, payment_status="unpaid"))
        assert client.post(WEBHOOK, content=body, headers=headers).json()["status"] == "failed"
        invoice = _invoice(client, admin_headers, one_invoice)
        assert invoice["status"] == "open" and Decimal(invoice["balance_due"]) == Decimal("800.00")

    def test_unknown_invoice_ignored(self, client, stripe_on):
        body, headers = _signed(_event("checkout.session.completed", str(uuid.uuid4())))
        resp = client.post(WEBHOOK, content=body, headers=headers)
        assert resp.status_code == 200 and resp.json()["handled"] is False

    def test_parent_checkout_creates_session(self, client, parent_login, stripe_on, one_invoice, monkeypatch):
        captured = {}

        def fake_create(**params):
            captured.update(params)
            return {"id": "cs_test_new", "url": "https://checkout.stripe.com/c/pay/cs_test_new"}

        import stripe
        monkeypatch.setattr(stripe.checkout.Session, "create", staticmethod(fake_create))
        assert client.get(f"{PARENT}/config", headers=parent_login).json()["online_payments"] is True
        resp = client.post(f"{PARENT}/invoices/{one_invoice}/checkout", headers=parent_login)
        assert resp.status_code == 200, resp.text
        assert resp.json()["url"].startswith("https://checkout.stripe.com/")
        assert captured["line_items"][0]["price_data"]["unit_amount"] == 80000
        assert captured["metadata"]["invoice_id"] == one_invoice
        assert captured["payment_method_types"] == ["card", "us_bank_account"]

    def test_paid_invoice_has_no_checkout(self, client, admin_headers, parent_login, stripe_on, one_invoice):
        client.post(f"{BASE}/invoices/{one_invoice}/payments", headers=admin_headers,
                    json={"amount": "800", "method": "cash", "send_receipt": False})
        assert client.post(f"{PARENT}/invoices/{one_invoice}/checkout", headers=parent_login).status_code == 400
