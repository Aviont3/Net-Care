# Tests for billing slice 4 (#40): settings, sibling discounts, late fees
# ============================================

from datetime import date
from decimal import Decimal

import pytest

from app.core.config import settings
from app.models.billing import TuitionPlan
from app.models.child import Child, ChildParent

BASE = f"{settings.API_V1_PREFIX}/billing"


def _plan(db, child, amount, frequency="monthly"):
    db.add(TuitionPlan(child_id=child.id, name="Tuition", amount=Decimal(amount), frequency=frequency,
                       start_date=date(2026, 9, 1), is_active=True))
    db.commit()


def _sibling(db, parent, first):
    kid = Child(first_name=first, last_name="Johnson", date_of_birth=date(2022, 1, 1),
                enrollment_date=date(2024, 1, 10), is_active=True)
    db.add(kid)
    db.commit()
    db.add(ChildParent(child_id=kid.id, parent_id=parent.id, relationship_type="mother", is_primary=True))
    db.commit()
    return kid


def _settings(client, headers, **changes):
    resp = client.put(f"{BASE}/settings", headers=headers, json=changes)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _generate(client, headers, **extra):
    return client.post(f"{BASE}/invoices/generate", headers=headers,
                       json={"year": 2026, "month": 12, "due_date": "2026-12-01", **extra}).json()


class TestSettings:
    def test_defaults_are_off(self, client, admin_headers):
        body = client.get(f"{BASE}/settings", headers=admin_headers).json()
        assert body["late_fee_enabled"] is False
        assert body["sibling_discount_enabled"] is False
        assert Decimal(body["late_fee_amount"]) == 0
        assert body["late_fee_grace_days"] == 5

    def test_update(self, client, admin_headers):
        body = _settings(client, admin_headers, late_fee_enabled=True, late_fee_amount="25",
                         late_fee_grace_days=3, sibling_discount_enabled=True, sibling_discount_percent="10")
        assert Decimal(body["late_fee_amount"]) == Decimal("25.00")
        assert Decimal(body["sibling_discount_percent"]) == Decimal("10.00")
        assert client.get(f"{BASE}/settings", headers=admin_headers).json()["late_fee_grace_days"] == 3

    @pytest.mark.parametrize("payload", [
        {"sibling_discount_percent": "101"},
        {"late_fee_amount": "-1"},
        {"late_fee_grace_days": -1},
    ])
    def test_rejects_bad_values(self, client, admin_headers, payload):
        assert client.put(f"{BASE}/settings", headers=admin_headers, json=payload).status_code == 422

    def test_staff_blocked(self, client, auth_headers):
        assert client.get(f"{BASE}/settings", headers=auth_headers).status_code == 403
        assert client.put(f"{BASE}/settings", headers=auth_headers, json={}).status_code == 403
        assert client.post(f"{BASE}/invoices/late-fees", headers=auth_headers, json={}).status_code == 403


class TestSiblingDiscount:
    def test_no_discount_while_off(self, client, admin_headers, db, test_child_with_parent, test_parent):
        _plan(db, test_child_with_parent, "1000")
        _plan(db, _sibling(db, test_parent, "Liam"), "900")
        body = _generate(client, admin_headers)
        assert Decimal(body["created"][0]["total"]) == Decimal("1900.00")
        assert Decimal(body["created"][0]["discount"]) == 0

    def test_discount_on_each_extra_child(self, client, admin_headers, db, test_child_with_parent, test_parent):
        _settings(client, admin_headers, sibling_discount_enabled=True, sibling_discount_percent="10")
        _plan(db, test_child_with_parent, "1000")
        _plan(db, _sibling(db, test_parent, "Liam"), "900")
        _plan(db, _sibling(db, test_parent, "Ava"), "800")
        body = _generate(client, admin_headers)
        family = body["created"][0]
        assert Decimal(family["discount"]) == Decimal("170.00")  # 10% of 900 + 10% of 800
        assert Decimal(family["total"]) == Decimal("2530.00")

        invoice = client.get(f"{BASE}/invoices/{family['invoice_id']}", headers=admin_headers).json()
        assert Decimal(invoice["subtotal"]) == Decimal("2700.00")
        assert Decimal(invoice["total"]) == Decimal("2530.00")
        discounts = [li for li in invoice["line_items"] if li["item_type"] == "discount"]
        assert sorted(li["description"] for li in discounts) == [
            "Sibling discount (10%) for Ava Johnson",
            "Sibling discount (10%) for Liam Johnson",
        ]

    def test_weekly_discount_uses_period_total(self, client, admin_headers, db, test_child_with_parent, test_parent):
        _settings(client, admin_headers, sibling_discount_enabled=True, sibling_discount_percent="12.5")
        _plan(db, test_child_with_parent, "1000")
        liam = _sibling(db, test_parent, "Liam")
        db.add(TuitionPlan(child_id=liam.id, name="Tuition", amount=Decimal("200"), frequency="weekly",
                           start_date=date(2026, 12, 7), is_active=True))
        db.commit()
        body = _generate(client, admin_headers, dry_run=True)
        # Liam: 4 weeks x 200 = 800, 12.5% = 100
        assert Decimal(body["created"][0]["discount"]) == Decimal("100.00")

    def test_only_child_gets_no_discount(self, client, admin_headers, db, test_child_with_parent):
        _settings(client, admin_headers, sibling_discount_enabled=True, sibling_discount_percent="10")
        _plan(db, test_child_with_parent, "1000")
        assert Decimal(_generate(client, admin_headers)["created"][0]["total"]) == Decimal("1000.00")


class TestLateFees:
    @pytest.fixture
    def invoice_id(self, client, admin_headers, db, test_child_with_parent):
        _plan(db, test_child_with_parent, "800")
        return _generate(client, admin_headers)["created"][0]["invoice_id"]

    def test_nothing_while_off(self, client, admin_headers, invoice_id):
        body = client.post(f"{BASE}/invoices/late-fees", headers=admin_headers, json={"as_of": "2026-12-20"}).json()
        assert body["enabled"] is False
        assert body["charged"] == []

    def test_respects_grace_days_and_charges_once(self, client, admin_headers, invoice_id):
        _settings(client, admin_headers, late_fee_enabled=True, late_fee_amount="25", late_fee_grace_days=5)
        # due Dec 1 + 5 grace days: Dec 6 is still on time
        on_time = client.post(f"{BASE}/invoices/late-fees", headers=admin_headers, json={"as_of": "2026-12-06"}).json()
        assert on_time["charged"] == []

        preview = client.post(f"{BASE}/invoices/late-fees", headers=admin_headers,
                              json={"as_of": "2026-12-07", "dry_run": True}).json()
        assert len(preview["charged"]) == 1
        invoice = client.get(f"{BASE}/invoices/{invoice_id}", headers=admin_headers).json()
        assert Decimal(invoice["total"]) == Decimal("800.00")

        charged = client.post(f"{BASE}/invoices/late-fees", headers=admin_headers, json={"as_of": "2026-12-07"}).json()
        assert charged["charged"][0]["family"] == "Jane Johnson"
        assert Decimal(charged["total_fees"]) == Decimal("25.00")
        invoice = client.get(f"{BASE}/invoices/{invoice_id}", headers=admin_headers).json()
        assert Decimal(invoice["total"]) == Decimal("825.00")
        assert Decimal(invoice["subtotal"]) == Decimal("800.00")
        assert invoice["line_items"][-1]["description"] == "Late fee (not paid by Dec 6)"

        again = client.post(f"{BASE}/invoices/late-fees", headers=admin_headers, json={"as_of": "2026-12-20"}).json()
        assert again["charged"] == []

    def test_paid_invoice_gets_no_fee(self, client, admin_headers, invoice_id):
        _settings(client, admin_headers, late_fee_enabled=True, late_fee_amount="25")
        client.post(f"{BASE}/invoices/{invoice_id}/payments", headers=admin_headers,
                    json={"amount": "800", "method": "cash"})
        body = client.post(f"{BASE}/invoices/late-fees", headers=admin_headers, json={"as_of": "2026-12-20"}).json()
        assert body["charged"] == []

    def test_waive_fee(self, client, admin_headers, invoice_id):
        _settings(client, admin_headers, late_fee_enabled=True, late_fee_amount="25")
        client.post(f"{BASE}/invoices/late-fees", headers=admin_headers, json={"as_of": "2026-12-20"})
        resp = client.delete(f"{BASE}/invoices/{invoice_id}/late-fee", headers=admin_headers)
        assert resp.status_code == 200
        assert Decimal(resp.json()["total"]) == Decimal("800.00")
        assert client.delete(f"{BASE}/invoices/{invoice_id}/late-fee", headers=admin_headers).status_code == 400

    def test_cannot_waive_fee_already_paid(self, client, admin_headers, invoice_id):
        _settings(client, admin_headers, late_fee_enabled=True, late_fee_amount="25")
        client.post(f"{BASE}/invoices/late-fees", headers=admin_headers, json={"as_of": "2026-12-20"})
        paid = client.post(f"{BASE}/invoices/{invoice_id}/payments", headers=admin_headers,
                           json={"amount": "825", "method": "cash"})
        assert paid.status_code == 201
        invoice = client.get(f"{BASE}/invoices/{invoice_id}", headers=admin_headers).json()
        assert invoice["status"] == "paid"
        assert client.delete(f"{BASE}/invoices/{invoice_id}/late-fee", headers=admin_headers).status_code == 400

    def test_partial_payment_still_charged(self, client, admin_headers, invoice_id):
        _settings(client, admin_headers, late_fee_enabled=True, late_fee_amount="15")
        client.post(f"{BASE}/invoices/{invoice_id}/payments", headers=admin_headers,
                    json={"amount": "500", "method": "check"})
        body = client.post(f"{BASE}/invoices/late-fees", headers=admin_headers, json={"as_of": "2026-12-20"}).json()
        assert Decimal(body["charged"][0]["balance_before"]) == Decimal("300.00")
        invoice = client.get(f"{BASE}/invoices/{invoice_id}", headers=admin_headers).json()
        assert Decimal(invoice["balance_due"]) == Decimal("315.00")
