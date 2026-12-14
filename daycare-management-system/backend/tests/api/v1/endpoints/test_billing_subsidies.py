# Tests for billing slice 5 (#40): subsidies and vouchers
# ============================================

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.config import settings
from app.models.billing import Subsidy, TuitionPlan
from app.models.child import Child, ChildParent

BASE = f"{settings.API_V1_PREFIX}/billing"


def _plan(db, child, amount, frequency="monthly", start=date(2026, 9, 1)):
    db.add(TuitionPlan(child_id=child.id, name="Tuition", amount=Decimal(amount), frequency=frequency,
                       start_date=start, is_active=True))
    db.commit()


def _subsidy(db, child, amount, frequency="monthly", start=date(2026, 9, 1), end=None,
             program="CCAP", payer="State Child Care Assistance"):
    subsidy = Subsidy(child_id=child.id, program_name=program, payer=payer, amount=Decimal(amount),
                      frequency=frequency, start_date=start, end_date=end, is_active=True)
    db.add(subsidy)
    db.commit()
    return subsidy


def _generate(client, headers, **extra):
    return client.post(f"{BASE}/invoices/generate", headers=headers,
                       json={"year": 2026, "month": 12, **extra}).json()


class TestSubsidyApi:
    def test_create_list_update_end(self, client, admin_headers, test_child):
        resp = client.post(f"{BASE}/subsidies", headers=admin_headers, json={
            "child_id": str(test_child.id), "program_name": "CCAP", "payer": "IDHS",
            "authorization_number": "A-123", "amount": "600", "frequency": "monthly",
            "start_date": "2026-09-01", "end_date": "2027-02-28",
        })
        assert resp.status_code == 201, resp.text
        subsidy = resp.json()
        assert subsidy["child_name"] == "Emma Johnson"
        assert Decimal(subsidy["amount"]) == Decimal("600.00")

        listed = client.get(f"{BASE}/subsidies?child_id={test_child.id}", headers=admin_headers).json()
        assert len(listed) == 1

        updated = client.put(f"{BASE}/subsidies/{subsidy['id']}", headers=admin_headers,
                             json={"end_date": "2027-08-31"})
        assert updated.json()["end_date"] == "2027-08-31"
        bad = client.put(f"{BASE}/subsidies/{subsidy['id']}", headers=admin_headers, json={"end_date": "2026-01-01"})
        assert bad.status_code == 422

        ended = client.delete(f"{BASE}/subsidies/{subsidy['id']}", headers=admin_headers)
        assert ended.json()["is_active"] is False
        assert client.get(f"{BASE}/subsidies", headers=admin_headers).json() == []

    @pytest.mark.parametrize("payload", [
        {"program_name": "", "amount": "10", "frequency": "monthly", "start_date": "2026-09-01"},
        {"program_name": "CCAP", "amount": "0", "frequency": "monthly", "start_date": "2026-09-01"},
        {"program_name": "CCAP", "amount": "10", "frequency": "daily", "start_date": "2026-09-01"},
    ])
    def test_rejects_bad_input(self, client, admin_headers, test_child, payload):
        resp = client.post(f"{BASE}/subsidies", headers=admin_headers, json={"child_id": str(test_child.id), **payload})
        assert resp.status_code == 422

    def test_unknown_child_and_subsidy(self, client, admin_headers):
        missing = "00000000-0000-0000-0000-000000000000"
        resp = client.post(f"{BASE}/subsidies", headers=admin_headers, json={
            "child_id": missing, "program_name": "CCAP", "amount": "10", "frequency": "monthly",
            "start_date": "2026-09-01"})
        assert resp.status_code == 404
        assert client.put(f"{BASE}/subsidies/{missing}", headers=admin_headers, json={}).status_code == 404
        assert client.delete(f"{BASE}/subsidies/{missing}", headers=admin_headers).status_code == 404

    def test_staff_blocked(self, client, auth_headers):
        assert client.get(f"{BASE}/subsidies", headers=auth_headers).status_code == 403
        assert client.get(f"{BASE}/subsidies/summary?year=2026&month=12", headers=auth_headers).status_code == 403


class TestSubsidyOnInvoices:
    def test_monthly_subsidy_credits_invoice(self, client, admin_headers, db, test_child_with_parent):
        _plan(db, test_child_with_parent, "1200")
        _subsidy(db, test_child_with_parent, "700")
        family = _generate(client, admin_headers)["created"][0]
        assert Decimal(family["subsidy"]) == Decimal("700.00")
        assert Decimal(family["total"]) == Decimal("500.00")

        invoice = client.get(f"{BASE}/invoices/{family['invoice_id']}", headers=admin_headers).json()
        credit = [li for li in invoice["line_items"] if li["item_type"] == "subsidy"]
        assert len(credit) == 1
        assert credit[0]["description"] == "CCAP for Emma Johnson"
        assert Decimal(credit[0]["amount"]) == Decimal("-700.00")
        assert Decimal(invoice["subtotal"]) == Decimal("1200.00")
        assert Decimal(invoice["balance_due"]) == Decimal("500.00")

    def test_weekly_subsidy_counts_each_week(self, client, admin_headers, db, test_child_with_parent):
        _plan(db, test_child_with_parent, "300", frequency="weekly", start=date(2026, 12, 7))
        _subsidy(db, test_child_with_parent, "120", frequency="weekly", start=date(2026, 12, 7))
        family = _generate(client, admin_headers)["created"][0]
        assert Decimal(family["subsidy"]) == Decimal("480.00")
        assert Decimal(family["total"]) == Decimal("720.00")

    def test_subsidy_never_exceeds_tuition(self, client, admin_headers, db, test_child_with_parent):
        _plan(db, test_child_with_parent, "500")
        _subsidy(db, test_child_with_parent, "650")
        family = _generate(client, admin_headers)["created"][0]
        assert Decimal(family["subsidy"]) == Decimal("500.00")
        assert Decimal(family["total"]) == Decimal("0.00")

    def test_subsidy_outside_authorization_is_ignored(self, client, admin_headers, db, test_child_with_parent):
        _plan(db, test_child_with_parent, "1000")
        _subsidy(db, test_child_with_parent, "400", end=date(2026, 11, 30))
        family = _generate(client, admin_headers)["created"][0]
        assert Decimal(family["subsidy"]) == Decimal("0.00")
        assert Decimal(family["total"]) == Decimal("1000.00")

    def test_inactive_subsidy_is_ignored(self, client, admin_headers, db, test_child_with_parent):
        _plan(db, test_child_with_parent, "1000")
        subsidy = _subsidy(db, test_child_with_parent, "400")
        subsidy.is_active = False
        db.commit()
        assert Decimal(_generate(client, admin_headers)["created"][0]["total"]) == Decimal("1000.00")

    def test_subsidy_after_sibling_discount(self, client, admin_headers, db, test_child_with_parent, test_parent):
        client.put(f"{BASE}/settings", headers=admin_headers,
                   json={"sibling_discount_enabled": True, "sibling_discount_percent": "10"})
        _plan(db, test_child_with_parent, "1000")
        liam = Child(first_name="Liam", last_name="Johnson", date_of_birth=date(2022, 1, 1),
                     enrollment_date=date(2024, 1, 10), is_active=True)
        db.add(liam)
        db.commit()
        db.add(ChildParent(child_id=liam.id, parent_id=test_parent.id, relationship_type="mother", is_primary=True))
        db.commit()
        _plan(db, liam, "800")
        # Liam: 800 - 80 discount = 720 room, subsidy of 750 is capped at 720
        _subsidy(db, liam, "750")
        family = _generate(client, admin_headers)["created"][0]
        assert Decimal(family["discount"]) == Decimal("80.00")
        assert Decimal(family["subsidy"]) == Decimal("720.00")
        assert Decimal(family["total"]) == Decimal("1000.00")

    def test_subsidy_without_tuition_adds_nothing(self, client, admin_headers, db, test_child_with_parent):
        _subsidy(db, test_child_with_parent, "400")
        assert _generate(client, admin_headers)["created"] == []


class TestSubsidySummary:
    def test_expected_from_each_program(self, client, admin_headers, db, test_child_with_parent, test_parent):
        _plan(db, test_child_with_parent, "1200")
        _subsidy(db, test_child_with_parent, "700")
        other = Child(first_name="Noah", last_name="Johnson", date_of_birth=date(2022, 1, 1),
                      enrollment_date=date(2024, 1, 10), is_active=True)
        db.add(other)
        db.commit()
        db.add(ChildParent(child_id=other.id, parent_id=test_parent.id, relationship_type="mother", is_primary=True))
        db.commit()
        _plan(db, other, "900")
        _subsidy(db, other, "250", program="Voucher", payer="County")
        _generate(client, admin_headers)

        summary = client.get(f"{BASE}/subsidies/summary?year=2026&month=12", headers=admin_headers).json()
        by_program = {p["program_name"]: p for p in summary["programs"]}
        assert Decimal(by_program["CCAP"]["expected_amount"]) == Decimal("700.00")
        assert by_program["CCAP"]["child_count"] == 1
        assert Decimal(by_program["Voucher"]["expected_amount"]) == Decimal("250.00")
        assert Decimal(summary["total_expected"]) == Decimal("950.00")

    def test_void_invoice_not_counted(self, client, admin_headers, db, test_child_with_parent):
        _plan(db, test_child_with_parent, "1200")
        _subsidy(db, test_child_with_parent, "700")
        invoice_id = _generate(client, admin_headers)["created"][0]["invoice_id"]
        client.post(f"{BASE}/invoices/{invoice_id}/void", headers=admin_headers, json={})
        summary = client.get(f"{BASE}/subsidies/summary?year=2026&month=12", headers=admin_headers).json()
        assert summary["programs"] == []

    def test_authorizations_ending_soon(self, client, admin_headers, db, test_child):
        soon = date.today() + timedelta(days=10)
        later = date.today() + timedelta(days=90)
        _subsidy(db, test_child, "100", end=soon)
        _subsidy(db, test_child, "100", end=later, program="Voucher")
        summary = client.get(f"{BASE}/subsidies/summary?year=2026&month=12", headers=admin_headers).json()
        assert len(summary["ending_soon"]) == 1
        assert summary["ending_soon"][0]["program_name"] == "CCAP"
        assert summary["ending_soon"][0]["days_left"] == 10
        assert summary["ending_soon"][0]["child_name"] == "Emma Johnson"
