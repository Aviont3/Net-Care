# Tests for billing slice 1 (#40): tuition plans and invoice generation
# ============================================

from datetime import date
from decimal import Decimal

import pytest

from app.core.config import settings
from app.models.billing import Invoice, TuitionPlan
from app.models.child import Child, ChildParent, Parent
from app.services.billing import charge_dates, generate_invoices

BASE = f"{settings.API_V1_PREFIX}/billing"


def _plan(child_id, amount="250.00", frequency="weekly", start=date(2026, 12, 7), end=None):
    return TuitionPlan(
        child_id=child_id,
        name="Tuition",
        amount=Decimal(amount),
        frequency=frequency,
        start_date=start,
        end_date=end,
        is_active=True,
    )


def _child(db, first, last="Johnson", active=True):
    child = Child(
        first_name=first,
        last_name=last,
        date_of_birth=date(2021, 3, 1),
        enrollment_date=date(2024, 1, 10),
        is_active=active,
    )
    db.add(child)
    db.commit()
    return child


def _link(db, child, parent, primary=True):
    db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type="mother", is_primary=primary))
    db.commit()


# ---------- charge dates ----------

class TestChargeDates:
    def test_weekly_counts_each_week_in_month(self):
        plan = _plan(None, frequency="weekly", start=date(2026, 12, 7))
        dates = charge_dates(plan, date(2026, 12, 1), date(2026, 12, 31))
        assert dates == [date(2026, 12, 7), date(2026, 12, 14), date(2026, 12, 21), date(2026, 12, 28)]

    def test_weekly_anchor_before_period(self):
        plan = _plan(None, frequency="weekly", start=date(2026, 11, 2))
        dates = charge_dates(plan, date(2026, 12, 1), date(2026, 12, 31))
        assert dates[0] == date(2026, 12, 7)
        assert len(dates) == 4

    def test_biweekly_every_other_week(self):
        plan = _plan(None, frequency="biweekly", start=date(2026, 11, 30))
        dates = charge_dates(plan, date(2026, 12, 1), date(2026, 12, 31))
        assert dates == [date(2026, 12, 14), date(2026, 12, 28)]

    def test_monthly_once_per_month(self):
        plan = _plan(None, frequency="monthly", start=date(2026, 9, 1))
        assert charge_dates(plan, date(2026, 12, 1), date(2026, 12, 31)) == [date(2026, 12, 1)]

    def test_monthly_clamps_to_short_month(self):
        plan = _plan(None, frequency="monthly", start=date(2026, 1, 31))
        assert charge_dates(plan, date(2027, 2, 1), date(2027, 2, 28)) == [date(2027, 2, 28)]

    def test_plan_end_date_stops_charges(self):
        plan = _plan(None, frequency="weekly", start=date(2026, 12, 7), end=date(2026, 12, 20))
        assert charge_dates(plan, date(2026, 12, 1), date(2026, 12, 31)) == [date(2026, 12, 7), date(2026, 12, 14)]

    def test_plan_starting_after_period_has_no_charges(self):
        plan = _plan(None, frequency="monthly", start=date(2027, 1, 1))
        assert charge_dates(plan, date(2026, 12, 1), date(2026, 12, 31)) == []


# ---------- plans API ----------

class TestTuitionPlansApi:
    def test_admin_creates_plan(self, client, admin_headers, test_child):
        resp = client.post(f"{BASE}/plans", headers=admin_headers, json={
            "child_id": str(test_child.id), "amount": "275.5", "frequency": "weekly", "start_date": "2026-12-07",
        })
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert Decimal(body["amount"]) == Decimal("275.50")
        assert body["child_name"] == "Emma Johnson"
        assert body["is_active"] is True

    def test_staff_cannot_manage_billing(self, client, auth_headers, test_child):
        resp = client.post(f"{BASE}/plans", headers=auth_headers, json={
            "child_id": str(test_child.id), "amount": "100", "frequency": "weekly", "start_date": "2026-12-07",
        })
        assert resp.status_code == 403
        assert client.get(f"{BASE}/invoices", headers=auth_headers).status_code == 403

    def test_requires_login(self, client):
        assert client.get(f"{BASE}/plans").status_code in (401, 403)

    def test_rejects_bad_frequency_and_amount(self, client, admin_headers, test_child):
        base = {"child_id": str(test_child.id), "start_date": "2026-12-07"}
        assert client.post(f"{BASE}/plans", headers=admin_headers,
                           json={**base, "amount": "100", "frequency": "daily"}).status_code == 422
        assert client.post(f"{BASE}/plans", headers=admin_headers,
                           json={**base, "amount": "0", "frequency": "weekly"}).status_code == 422
        assert client.post(f"{BASE}/plans", headers=admin_headers,
                           json={**base, "amount": "100", "frequency": "weekly",
                                 "end_date": "2026-12-01"}).status_code == 422

    def test_unknown_child_is_404(self, client, admin_headers):
        resp = client.post(f"{BASE}/plans", headers=admin_headers, json={
            "child_id": "00000000-0000-0000-0000-000000000000",
            "amount": "100", "frequency": "weekly", "start_date": "2026-12-07",
        })
        assert resp.status_code == 404

    def test_update_and_end_plan(self, client, admin_headers, db, test_child):
        plan = _plan(test_child.id)
        db.add(plan)
        db.commit()
        resp = client.put(f"{BASE}/plans/{plan.id}", headers=admin_headers, json={"amount": "300"})
        assert resp.status_code == 200
        assert Decimal(resp.json()["amount"]) == Decimal("300.00")

        bad = client.put(f"{BASE}/plans/{plan.id}", headers=admin_headers, json={"end_date": "2026-01-01"})
        assert bad.status_code == 422

        ended = client.delete(f"{BASE}/plans/{plan.id}", headers=admin_headers)
        assert ended.status_code == 200
        assert ended.json()["is_active"] is False
        assert client.get(f"{BASE}/plans", headers=admin_headers).json() == []
        assert len(client.get(f"{BASE}/plans?active_only=false", headers=admin_headers).json()) == 1


# ---------- invoice generation ----------

class TestInvoiceGeneration:
    def test_month_invoice_for_family(self, client, admin_headers, db, test_child_with_parent):
        db.add(_plan(test_child_with_parent.id, amount="250", frequency="weekly", start=date(2026, 12, 7)))
        db.commit()
        resp = client.post(f"{BASE}/invoices/generate", headers=admin_headers,
                           json={"year": 2026, "month": 12, "due_date": "2026-12-05"})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["period_start"] == "2026-12-01" and body["period_end"] == "2026-12-31"
        assert len(body["created"]) == 1
        family = body["created"][0]
        assert family["family"] == "Jane Johnson"
        assert family["line_count"] == 4
        assert Decimal(family["total"]) == Decimal("1000.00")
        assert family["invoice_number"] == "INV-202612-0001"

        invoice = client.get(f"{BASE}/invoices/{family['invoice_id']}", headers=admin_headers).json()
        assert invoice["status"] == "open"
        assert invoice["due_date"] == "2026-12-05"
        assert Decimal(invoice["balance_due"]) == Decimal("1000.00")
        assert [li["service_date"] for li in invoice["line_items"]] == [
            "2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28"]
        assert invoice["line_items"][0]["description"] == "Tuition for Emma Johnson, week of Dec 7"

    def test_siblings_share_one_family_invoice(self, client, admin_headers, db, test_child_with_parent, test_parent):
        sibling = _child(db, "Liam")
        _link(db, sibling, test_parent)
        db.add(_plan(test_child_with_parent.id, amount="1000", frequency="monthly", start=date(2026, 9, 1)))
        db.add(_plan(sibling.id, amount="900", frequency="monthly", start=date(2026, 9, 1)))
        db.commit()
        body = client.post(f"{BASE}/invoices/generate", headers=admin_headers,
                           json={"year": 2026, "month": 12}).json()
        assert len(body["created"]) == 1
        assert Decimal(body["created"][0]["total"]) == Decimal("1900.00")
        assert Decimal(body["total_billed"]) == Decimal("1900.00")

    def test_running_twice_does_not_double_bill(self, client, admin_headers, db, test_child_with_parent):
        db.add(_plan(test_child_with_parent.id, frequency="monthly", start=date(2026, 9, 1)))
        db.commit()
        first = client.post(f"{BASE}/invoices/generate", headers=admin_headers, json={"year": 2026, "month": 12}).json()
        second = client.post(f"{BASE}/invoices/generate", headers=admin_headers, json={"year": 2026, "month": 12}).json()
        assert len(first["created"]) == 1
        assert second["created"] == []
        assert second["skipped_existing"] == [{"family": "Jane Johnson", "invoice_number": "INV-202612-0001"}]
        assert db.query(Invoice).count() == 1

    def test_dry_run_saves_nothing(self, client, admin_headers, db, test_child_with_parent):
        db.add(_plan(test_child_with_parent.id, amount="410", frequency="monthly", start=date(2026, 9, 1)))
        db.commit()
        body = client.post(f"{BASE}/invoices/generate", headers=admin_headers,
                           json={"year": 2026, "month": 12, "dry_run": True}).json()
        assert body["dry_run"] is True
        assert Decimal(body["created"][0]["total"]) == Decimal("410.00")
        assert body["created"][0]["invoice_id"] is None
        assert db.query(Invoice).count() == 0

    def test_skips_inactive_children_and_plans(self, client, admin_headers, db, test_parent):
        gone = _child(db, "Mia", active=False)
        _link(db, gone, test_parent)
        db.add(_plan(gone.id, frequency="monthly", start=date(2026, 9, 1)))
        stay = _child(db, "Noah")
        _link(db, stay, test_parent)
        ended = _plan(stay.id, frequency="monthly", start=date(2026, 9, 1))
        ended.is_active = False
        db.add(ended)
        db.commit()
        body = client.post(f"{BASE}/invoices/generate", headers=admin_headers, json={"year": 2026, "month": 12}).json()
        assert body["created"] == []

    def test_reports_children_without_parent(self, client, admin_headers, db, test_child):
        db.add(_plan(test_child.id, frequency="monthly", start=date(2026, 9, 1)))
        db.commit()
        body = client.post(f"{BASE}/invoices/generate", headers=admin_headers, json={"year": 2026, "month": 12}).json()
        assert body["created"] == []
        assert body["children_without_parent"] == ["Emma Johnson"]

    def test_bills_primary_parent(self, db, test_child):
        other = Parent(first_name="Sam", last_name="Johnson", phone_primary="555-1")
        primary = Parent(first_name="Ana", last_name="Johnson", phone_primary="555-2")
        db.add_all([other, primary])
        db.commit()
        _link(db, test_child, other, primary=False)
        _link(db, test_child, primary, primary=True)
        db.add(_plan(test_child.id, frequency="monthly", start=date(2026, 9, 1)))
        db.commit()
        result = generate_invoices(db, date(2026, 12, 1), date(2026, 12, 31), date(2026, 12, 1), date(2026, 12, 1))
        assert result["created"][0]["family"] == "Ana Johnson"

    def test_invoice_numbers_count_up(self, client, admin_headers, db, test_child_with_parent):
        other_parent = Parent(first_name="Zoe", last_name="Smith", phone_primary="555-9")
        db.add(other_parent)
        db.commit()
        kid = _child(db, "Ava", last="Smith")
        _link(db, kid, other_parent)
        db.add(_plan(test_child_with_parent.id, frequency="monthly", start=date(2026, 9, 1)))
        db.add(_plan(kid.id, frequency="monthly", start=date(2026, 9, 1)))
        db.commit()
        body = client.post(f"{BASE}/invoices/generate", headers=admin_headers, json={"year": 2026, "month": 12}).json()
        assert sorted(f["invoice_number"] for f in body["created"]) == ["INV-202612-0001", "INV-202612-0002"]

    @pytest.mark.parametrize("payload", [
        {"year": 2026},
        {"period_start": "2026-12-01"},
        {"year": 2026, "month": 12, "period_start": "2026-12-01", "period_end": "2026-12-31"},
        {},
    ])
    def test_rejects_unclear_period(self, client, admin_headers, payload):
        assert client.post(f"{BASE}/invoices/generate", headers=admin_headers, json=payload).status_code == 422

    def test_rejects_reversed_or_long_range(self, client, admin_headers):
        reversed_range = {"period_start": "2026-12-31", "period_end": "2026-12-01"}
        long_range = {"period_start": "2026-01-01", "period_end": "2026-06-30"}
        assert client.post(f"{BASE}/invoices/generate", headers=admin_headers, json=reversed_range).status_code == 400
        assert client.post(f"{BASE}/invoices/generate", headers=admin_headers, json=long_range).status_code == 400


# ---------- listing and voiding ----------

class TestInvoiceListAndVoid:
    def _make(self, client, admin_headers, db, child):
        db.add(_plan(child.id, amount="500", frequency="monthly", start=date(2026, 9, 1)))
        db.commit()
        body = client.post(f"{BASE}/invoices/generate", headers=admin_headers, json={"year": 2026, "month": 12}).json()
        return body["created"][0]["invoice_id"]

    def test_list_and_filter(self, client, admin_headers, db, test_child_with_parent):
        self._make(client, admin_headers, db, test_child_with_parent)
        all_invoices = client.get(f"{BASE}/invoices", headers=admin_headers).json()
        assert len(all_invoices) == 1
        assert all_invoices[0]["family_name"] == "Jane Johnson"
        assert client.get(f"{BASE}/invoices?status=paid", headers=admin_headers).json() == []
        assert client.get(f"{BASE}/invoices?status=bogus", headers=admin_headers).status_code == 400

    def test_void_then_rebill(self, client, admin_headers, db, test_child_with_parent):
        invoice_id = self._make(client, admin_headers, db, test_child_with_parent)
        voided = client.post(f"{BASE}/invoices/{invoice_id}/void", headers=admin_headers,
                             json={"reason": "Wrong amount"})
        assert voided.status_code == 200
        body = voided.json()
        assert body["status"] == "void"
        assert Decimal(body["balance_due"]) == Decimal("0.00")
        assert "Wrong amount" in body["notes"]

        again = client.post(f"{BASE}/invoices/{invoice_id}/void", headers=admin_headers, json={})
        assert again.status_code == 400

        rebill = client.post(f"{BASE}/invoices/generate", headers=admin_headers, json={"year": 2026, "month": 12}).json()
        assert len(rebill["created"]) == 1
        assert rebill["created"][0]["invoice_number"] == "INV-202612-0002"

    def test_cannot_void_with_payments(self, client, admin_headers, db, test_child_with_parent):
        invoice_id = self._make(client, admin_headers, db, test_child_with_parent)
        invoice = db.query(Invoice).first()
        invoice.amount_paid = Decimal("100.00")
        db.commit()
        resp = client.post(f"{BASE}/invoices/{invoice_id}/void", headers=admin_headers, json={})
        assert resp.status_code == 400

    def test_missing_invoice_is_404(self, client, admin_headers):
        missing = "00000000-0000-0000-0000-000000000000"
        assert client.get(f"{BASE}/invoices/{missing}", headers=admin_headers).status_code == 404
        assert client.post(f"{BASE}/invoices/{missing}/void", headers=admin_headers, json={}).status_code == 404
