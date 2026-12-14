# Tests for billing slice 3 (#40): payments recorded by hand, balances, receipts
# ============================================

from datetime import date
from decimal import Decimal

import pytest

from app.core.config import settings
from app.models.billing import Invoice, Payment, TuitionPlan

BASE = f"{settings.API_V1_PREFIX}/billing"


@pytest.fixture
def invoice_id(client, admin_headers, db, test_child_with_parent):
    db.add(TuitionPlan(child_id=test_child_with_parent.id, name="Tuition", amount=Decimal("800"),
                       frequency="monthly", start_date=date(2026, 9, 1), is_active=True))
    db.commit()
    body = client.post(f"{BASE}/invoices/generate", headers=admin_headers,
                       json={"year": 2026, "month": 12, "due_date": "2026-12-05"}).json()
    return body["created"][0]["invoice_id"]


def _pay(client, headers, invoice_id, amount, method="cash", **extra):
    return client.post(f"{BASE}/invoices/{invoice_id}/payments", headers=headers,
                       json={"amount": amount, "method": method, **extra})


class TestRecordPayment:
    def test_partial_then_full_payment(self, client, admin_headers, invoice_id):
        first = _pay(client, admin_headers, invoice_id, "300", "check", reference="1042", paid_on="2026-12-03")
        assert first.status_code == 201, first.text
        assert first.json()["receipt_number"] == "RCPT-202612-0001"
        assert first.json()["reference"] == "1042"

        invoice = client.get(f"{BASE}/invoices/{invoice_id}", headers=admin_headers).json()
        assert invoice["status"] == "open"
        assert Decimal(invoice["amount_paid"]) == Decimal("300.00")
        assert Decimal(invoice["balance_due"]) == Decimal("500.00")
        assert len(invoice["payments"]) == 1

        second = _pay(client, admin_headers, invoice_id, "500", paid_on="2026-12-10")
        assert second.json()["receipt_number"] == "RCPT-202612-0002"
        invoice = client.get(f"{BASE}/invoices/{invoice_id}", headers=admin_headers).json()
        assert invoice["status"] == "paid"
        assert Decimal(invoice["balance_due"]) == Decimal("0.00")

    def test_refuses_overpayment(self, client, admin_headers, invoice_id):
        resp = _pay(client, admin_headers, invoice_id, "800.01")
        assert resp.status_code == 400
        assert "800.00" in resp.json()["detail"]

    def test_refuses_payment_on_paid_invoice(self, client, admin_headers, invoice_id):
        _pay(client, admin_headers, invoice_id, "800")
        assert _pay(client, admin_headers, invoice_id, "1").status_code == 400

    def test_refuses_payment_on_void_invoice(self, client, admin_headers, invoice_id):
        client.post(f"{BASE}/invoices/{invoice_id}/void", headers=admin_headers, json={})
        resp = _pay(client, admin_headers, invoice_id, "10")
        assert resp.status_code == 400
        assert "void" in resp.json()["detail"]

    @pytest.mark.parametrize("payload", [
        {"amount": "0", "method": "cash"},
        {"amount": "-5", "method": "cash"},
        {"amount": "10", "method": "card"},
        {"amount": "10.001", "method": "cash"},
    ])
    def test_rejects_bad_input(self, client, admin_headers, invoice_id, payload):
        resp = client.post(f"{BASE}/invoices/{invoice_id}/payments", headers=admin_headers, json=payload)
        assert resp.status_code == 422

    def test_paid_on_defaults_to_today(self, client, admin_headers, invoice_id):
        body = _pay(client, admin_headers, invoice_id, "50").json()
        assert body["paid_on"] == date.today().isoformat()

    def test_staff_cannot_record_payments(self, client, auth_headers, invoice_id):
        assert _pay(client, auth_headers, invoice_id, "50").status_code == 403
        assert client.get(f"{BASE}/payments", headers=auth_headers).status_code == 403
        assert client.get(f"{BASE}/balances", headers=auth_headers).status_code == 403

    def test_unknown_invoice_is_404(self, client, admin_headers):
        missing = "00000000-0000-0000-0000-000000000000"
        assert _pay(client, admin_headers, missing, "10").status_code == 404

    def test_invoice_with_payment_cannot_be_voided(self, client, admin_headers, invoice_id):
        _pay(client, admin_headers, invoice_id, "100")
        assert client.post(f"{BASE}/invoices/{invoice_id}/void", headers=admin_headers, json={}).status_code == 400


class TestVoidPayment:
    def test_void_reopens_invoice(self, client, admin_headers, invoice_id):
        payment = _pay(client, admin_headers, invoice_id, "800").json()
        resp = client.post(f"{BASE}/payments/{payment['id']}/void", headers=admin_headers,
                           json={"reason": "Check bounced"})
        assert resp.status_code == 200
        assert resp.json()["is_void"] is True
        assert resp.json()["void_reason"] == "Check bounced"

        invoice = client.get(f"{BASE}/invoices/{invoice_id}", headers=admin_headers).json()
        assert invoice["status"] == "open"
        assert Decimal(invoice["balance_due"]) == Decimal("800.00")

        again = client.post(f"{BASE}/payments/{payment['id']}/void", headers=admin_headers, json={})
        assert again.status_code == 400

    def test_void_hides_from_history_by_default(self, client, admin_headers, invoice_id):
        payment = _pay(client, admin_headers, invoice_id, "100").json()
        _pay(client, admin_headers, invoice_id, "200")
        client.post(f"{BASE}/payments/{payment['id']}/void", headers=admin_headers, json={})
        assert len(client.get(f"{BASE}/payments", headers=admin_headers).json()) == 1
        assert len(client.get(f"{BASE}/payments?include_void=true", headers=admin_headers).json()) == 2

    def test_missing_payment_is_404(self, client, admin_headers):
        missing = "00000000-0000-0000-0000-000000000000"
        assert client.post(f"{BASE}/payments/{missing}/void", headers=admin_headers, json={}).status_code == 404
        assert client.get(f"{BASE}/payments/{missing}/receipt", headers=admin_headers).status_code == 404


class TestReceiptsAndBalances:
    def test_receipt(self, client, admin_headers, invoice_id, test_admin):
        payment = _pay(client, admin_headers, invoice_id, "250", "money_order", reference="MO-77",
                       paid_on="2026-12-04").json()
        receipt = client.get(f"{BASE}/payments/{payment['id']}/receipt", headers=admin_headers).json()
        assert receipt["receipt_number"] == "RCPT-202612-0001"
        assert receipt["family_name"] == "Jane Johnson"
        assert receipt["invoice_number"] == "INV-202612-0001"
        assert Decimal(receipt["amount"]) == Decimal("250.00")
        assert receipt["method"] == "money_order"
        assert Decimal(receipt["balance_remaining"]) == Decimal("550.00")
        assert receipt["recorded_by"] == f"{test_admin.first_name} {test_admin.last_name}"

    def test_history_filters_by_family_and_date(self, client, admin_headers, invoice_id, test_parent):
        _pay(client, admin_headers, invoice_id, "100", paid_on="2026-12-02")
        _pay(client, admin_headers, invoice_id, "100", paid_on="2026-12-20")
        history = client.get(f"{BASE}/payments?parent_id={test_parent.id}", headers=admin_headers).json()
        assert [p["paid_on"] for p in history] == ["2026-12-20", "2026-12-02"]
        window = client.get(f"{BASE}/payments?start_date=2026-12-10", headers=admin_headers).json()
        assert len(window) == 1

    def test_family_balances(self, client, admin_headers, invoice_id):
        balances = client.get(f"{BASE}/balances", headers=admin_headers).json()
        assert len(balances) == 1
        assert balances[0]["family"] == "Jane Johnson"
        assert Decimal(balances[0]["balance_due"]) == Decimal("800.00")
        assert balances[0]["oldest_due_date"] == "2026-12-05"

        _pay(client, admin_headers, invoice_id, "800")
        assert client.get(f"{BASE}/balances", headers=admin_headers).json() == []

    def test_payment_parent_matches_invoice(self, client, admin_headers, invoice_id, db):
        _pay(client, admin_headers, invoice_id, "10")
        payment = db.query(Payment).first()
        invoice = db.query(Invoice).first()
        assert payment.parent_id == invoice.parent_id
