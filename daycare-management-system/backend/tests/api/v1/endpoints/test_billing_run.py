# Tests for billing slice 7 (#40): the daily billing run
# ============================================

from datetime import date
from decimal import Decimal

import pytest

from app.core.config import settings
from app.jobs.billing_run import run as job_run
from app.models.billing import BillingSettings, Invoice, InvoiceLineItem, TuitionPlan

BASE = f"{settings.API_V1_PREFIX}/billing"


@pytest.fixture
def plan(db, test_child_with_parent):
    db.add(TuitionPlan(child_id=test_child_with_parent.id, name="Tuition", amount=Decimal("800"),
                       frequency="monthly", start_date=date(2026, 9, 1), is_active=True))
    db.commit()


def _rules(client, headers, **changes):
    r = client.put(f"{BASE}/settings", headers=headers, json=changes)
    assert r.status_code == 200, r.text
    return r.json()


def _run(client, headers, run_date, dry_run=False):
    r = client.post(f"{BASE}/run", headers=headers, json={"run_date": run_date, "dry_run": dry_run})
    assert r.status_code == 200, r.text
    return r.json()


class TestSettings:
    def test_auto_run_starts_off_with_defaults(self, client, admin_headers):
        body = client.get(f"{BASE}/settings", headers=admin_headers).json()
        assert body["auto_invoice_enabled"] is False
        assert body["invoice_day"] == 1
        assert body["invoice_due_days"] == 5
        assert body["last_run_at"] is None

    @pytest.mark.parametrize("changes", [{"invoice_day": 0}, {"invoice_day": 29}, {"invoice_due_days": -1}, {"invoice_due_days": 61}])
    def test_rejects_bad_values(self, client, admin_headers, changes):
        assert client.put(f"{BASE}/settings", headers=admin_headers, json=changes).status_code == 422


class TestRun:
    def test_does_nothing_while_off(self, client, admin_headers, db, plan):
        body = _run(client, admin_headers, "2027-01-03")
        assert body["invoices_ran"] is False
        assert body["invoice_note"] == "Automatic invoices are off."
        assert body["late_fees_ran"] is False
        assert db.query(Invoice).count() == 0
        # The run is still recorded so an admin can see the job is alive.
        assert client.get(f"{BASE}/settings", headers=admin_headers).json()["last_run_at"] is not None

    def test_waits_for_invoice_day(self, client, admin_headers, db, plan):
        _rules(client, admin_headers, auto_invoice_enabled=True, invoice_day=3)
        body = _run(client, admin_headers, "2027-01-02")
        assert body["invoices_ran"] is False
        assert "day 3" in body["invoice_note"]
        assert db.query(Invoice).count() == 0

    def test_creates_month_invoices_with_due_date(self, client, admin_headers, db, plan):
        _rules(client, admin_headers, auto_invoice_enabled=True, invoice_day=1, invoice_due_days=7)
        body = _run(client, admin_headers, "2027-01-02")
        assert body["invoices_ran"] is True
        assert body["period_start"] == "2027-01-01" and body["period_end"] == "2027-01-31"
        assert body["due_date"] == "2027-01-09"
        assert body["invoices_created"] == 1
        assert Decimal(body["total_billed"]) == Decimal("800.00")
        inv = db.query(Invoice).one()
        assert inv.issue_date == date(2027, 1, 2) and inv.due_date == date(2027, 1, 9)
        assert inv.created_by is None

    def test_running_twice_never_double_bills(self, client, admin_headers, db, plan):
        _rules(client, admin_headers, auto_invoice_enabled=True)
        _run(client, admin_headers, "2027-01-01")
        second = _run(client, admin_headers, "2027-01-02")
        assert second["invoices_created"] == 0
        assert second["families_skipped"] == 1
        assert db.query(Invoice).count() == 1

    def test_dry_run_saves_nothing(self, client, admin_headers, db, plan):
        _rules(client, admin_headers, auto_invoice_enabled=True)
        body = _run(client, admin_headers, "2027-01-05", dry_run=True)
        assert body["invoices_created"] == 1
        assert db.query(Invoice).count() == 0
        assert client.get(f"{BASE}/settings", headers=admin_headers).json()["last_run_at"] is None

    def test_adds_late_fees_when_on(self, client, admin_headers, db, plan):
        _rules(client, admin_headers, auto_invoice_enabled=True, invoice_due_days=5,
               late_fee_enabled=True, late_fee_amount="25", late_fee_grace_days=2)
        _run(client, admin_headers, "2027-01-01")           # due Jan 6, fee after Jan 8
        assert _run(client, admin_headers, "2027-01-08")["late_fees_added"] == 0
        later = _run(client, admin_headers, "2027-01-09")
        assert later["late_fees_ran"] is True
        assert later["late_fees_added"] == 1
        assert Decimal(later["late_fee_total"]) == Decimal("25.00")
        assert _run(client, admin_headers, "2027-01-10")["late_fees_added"] == 0   # once per invoice
        assert db.query(InvoiceLineItem).filter(InvoiceLineItem.item_type == "fee").count() == 1

    def test_records_last_run_note(self, client, admin_headers, plan):
        _rules(client, admin_headers, auto_invoice_enabled=True)
        _run(client, admin_headers, "2027-01-01")
        note = client.get(f"{BASE}/settings", headers=admin_headers).json()["last_run_note"]
        assert "1 new invoice" in note and "January 2027" in note

    def test_admin_only(self, client, auth_headers):
        r = client.post(f"{BASE}/run", headers=auth_headers, json={})
        assert r.status_code == 403


class TestJob:
    def test_job_uses_same_rules(self, db, plan):
        row = db.query(BillingSettings).first() or BillingSettings()
        row.auto_invoice_enabled = True
        db.add(row)
        db.commit()
        summary = job_run(db, ["--date", "2027-02-01"])
        assert summary["invoices_created"] == 1
        assert db.query(Invoice).count() == 1
        assert job_run(db, ["--date", "2027-02-01"])["invoices_created"] == 0

    def test_job_dry_run(self, db, plan):
        row = db.query(BillingSettings).first() or BillingSettings()
        row.auto_invoice_enabled = True
        db.add(row)
        db.commit()
        assert job_run(db, ["--date", "2027-02-01", "--dry-run"])["invoices_created"] == 1
        assert db.query(Invoice).count() == 0
