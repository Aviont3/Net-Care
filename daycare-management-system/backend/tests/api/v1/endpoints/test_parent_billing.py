# Tests for billing slice 6 (#40): parents see their own invoices, read-only
# ============================================

from datetime import date
from decimal import Decimal

import pytest

from app.core.config import settings
from app.core.security import get_password_hash
from app.models.billing import TuitionPlan
from app.models.child import Child, ChildParent, Parent
from app.models.user import User

ADMIN = f"{settings.API_V1_PREFIX}/billing"
MINE = f"{settings.API_V1_PREFIX}/parent/billing"


def _login(client, email, password):
    r = client.post(f"{settings.API_V1_PREFIX}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _parent_user(db, email, link_to=None):
    user = User(email=email, password_hash=get_password_hash("parentpass1"),
                first_name="P", last_name="User", role="parent", is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    if link_to is not None:
        link_to.user_id = user.id
        db.commit()
    return user


def _family(db, first, last, email, tuition="600"):
    parent = Parent(first_name=first, last_name=last, email=email, phone_primary="555-0199")
    child = Child(first_name="Kid", last_name=last, date_of_birth=date(2021, 3, 1),
                  enrollment_date=date(2024, 1, 1), is_active=True)
    db.add_all([parent, child])
    db.commit()
    db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type="father",
                       is_primary=True, can_pickup=True, has_custody=True))
    db.add(TuitionPlan(child_id=child.id, name="Tuition", amount=Decimal(tuition),
                       frequency="monthly", start_date=date(2026, 9, 1), is_active=True))
    db.commit()
    return parent, child


@pytest.fixture
def billed(client, db, admin_headers, test_child_with_parent, test_parent):
    """Jane's family and the Smith family, each with a December invoice."""
    db.add(TuitionPlan(child_id=test_child_with_parent.id, name="Tuition", amount=Decimal("800"),
                       frequency="monthly", start_date=date(2026, 9, 1), is_active=True))
    db.commit()
    smith, _ = _family(db, "Sam", "Smith", "sam.smith@example.com")
    body = client.post(f"{ADMIN}/invoices/generate", headers=admin_headers,
                       json={"year": 2026, "month": 12, "due_date": "2026-12-05"}).json()
    by_parent = {c["parent_id"]: c["invoice_id"] for c in body["created"]}
    return {
        "jane_invoice": by_parent[str(test_parent.id)],
        "smith_invoice": by_parent[str(smith.id)],
        "smith": smith,
    }


@pytest.fixture
def jane_headers(client, db, test_parent):
    _parent_user(db, test_parent.email, link_to=test_parent)
    return _login(client, test_parent.email, "parentpass1")


def _pay(client, headers, invoice_id, amount, **extra):
    r = client.post(f"{ADMIN}/invoices/{invoice_id}/payments", headers=headers,
                    json={"amount": amount, "method": "check", **extra})
    assert r.status_code == 201, r.text
    return r.json()


class TestParentBillingOverview:
    def test_parent_sees_only_their_invoice(self, client, billed, jane_headers):
        r = client.get(MINE, headers=jane_headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert [inv["id"] for inv in body["invoices"]] == [billed["jane_invoice"]]
        assert Decimal(body["balance_due"]) == Decimal("800.00")
        assert body["open_invoice_count"] == 1
        assert body["next_due_date"] == "2026-12-05"
        lines = body["invoices"][0]["line_items"]
        assert len(lines) == 1 and Decimal(lines[0]["amount"]) == Decimal("800.00")

    def test_overdue_flag(self, client, billed, jane_headers):
        # Due Dec 5 2026; the test clock is today, so compare against it.
        body = client.get(MINE, headers=jane_headers).json()
        assert body["overdue"] == (date(2026, 12, 5) < date.today())

    def test_payments_reduce_balance_and_hide_internal_fields(self, client, admin_headers, billed, jane_headers):
        _pay(client, admin_headers, billed["jane_invoice"], "300", reference="1042",
             notes="internal note", paid_on="2026-12-03")
        body = client.get(MINE, headers=jane_headers).json()
        inv = body["invoices"][0]
        assert Decimal(body["balance_due"]) == Decimal("500.00")
        assert Decimal(inv["amount_paid"]) == Decimal("300.00")
        assert len(inv["payments"]) == 1
        payment = inv["payments"][0]
        assert payment["reference"] == "1042"
        assert "notes" not in payment and "recorded_by" not in payment
        assert "notes" not in inv and "parent_id" not in inv

    def test_paid_invoice_counts_nothing_owed(self, client, admin_headers, billed, jane_headers):
        _pay(client, admin_headers, billed["jane_invoice"], "800")
        body = client.get(MINE, headers=jane_headers).json()
        assert body["invoices"][0]["status"] == "paid"
        assert Decimal(body["balance_due"]) == Decimal("0.00")
        assert body["open_invoice_count"] == 0
        assert body["next_due_date"] is None
        assert body["overdue"] is False

    def test_void_invoice_and_void_payment_hidden(self, client, admin_headers, billed, jane_headers):
        p = _pay(client, admin_headers, billed["jane_invoice"], "100")
        client.post(f"{ADMIN}/payments/{p['id']}/void", headers=admin_headers, json={"reason": "typo"})
        assert client.get(MINE, headers=jane_headers).json()["invoices"][0]["payments"] == []
        client.post(f"{ADMIN}/invoices/{billed['jane_invoice']}/void", headers=admin_headers, json={})
        body = client.get(MINE, headers=jane_headers).json()
        assert body["invoices"] == []
        assert Decimal(body["balance_due"]) == Decimal("0.00")

    def test_parent_with_no_invoices_gets_empty_overview(self, client, db, jane_headers):
        body = client.get(MINE, headers=jane_headers).json()
        assert body["invoices"] == [] and body["open_invoice_count"] == 0

    def test_staff_and_admin_get_403(self, client, auth_headers, admin_headers):
        assert client.get(MINE, headers=auth_headers).status_code == 403
        assert client.get(MINE, headers=admin_headers).status_code == 403

    def test_requires_login(self, client):
        assert client.get(MINE).status_code in (401, 403)


class TestParentLookup:
    def test_link_wins_over_email(self, client, db, billed, test_parent):
        # An account whose email matches Jane but is linked to the Smith record sees only Smith.
        _parent_user(db, test_parent.email, link_to=billed["smith"])
        headers = _login(client, test_parent.email, "parentpass1")
        ids = [inv["id"] for inv in client.get(MINE, headers=headers).json()["invoices"]]
        assert ids == [billed["smith_invoice"]]

    def test_legacy_email_match_when_unique(self, client, db, billed, test_parent):
        _parent_user(db, test_parent.email)  # not linked
        headers = _login(client, test_parent.email, "parentpass1")
        ids = [inv["id"] for inv in client.get(MINE, headers=headers).json()["invoices"]]
        assert ids == [billed["jane_invoice"]]

    def test_ambiguous_email_shows_nothing(self, client, db, billed, test_parent):
        db.add(Parent(first_name="Other", last_name="Person", email=test_parent.email, phone_primary="555-0100"))
        db.commit()
        _parent_user(db, test_parent.email)  # not linked, two Parent rows share the email
        headers = _login(client, test_parent.email, "parentpass1")
        assert client.get(MINE, headers=headers).json()["invoices"] == []

    def test_email_ignored_when_record_linked_to_someone_else(self, client, db, billed, test_parent):
        other = _parent_user(db, "someone.else@example.com", link_to=test_parent)
        assert other.id is not None
        _parent_user(db, test_parent.email)  # same email, but Jane's record belongs to the other account
        headers = _login(client, test_parent.email, "parentpass1")
        assert client.get(MINE, headers=headers).json()["invoices"] == []


class TestParentReceipt:
    def test_own_receipt(self, client, admin_headers, billed, jane_headers):
        p = _pay(client, admin_headers, billed["jane_invoice"], "250", paid_on="2026-12-04")
        r = client.get(f"{MINE}/payments/{p['id']}/receipt", headers=jane_headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["receipt_number"] == p["receipt_number"]
        assert body["family_name"] == "Jane Johnson"
        assert Decimal(body["balance_remaining"]) == Decimal("550.00")
        assert body["recorded_by"] is None

    def test_other_familys_receipt_is_404(self, client, admin_headers, billed, jane_headers):
        p = _pay(client, admin_headers, billed["smith_invoice"], "100")
        assert client.get(f"{MINE}/payments/{p['id']}/receipt", headers=jane_headers).status_code == 404

    def test_void_receipt_is_404(self, client, admin_headers, billed, jane_headers):
        p = _pay(client, admin_headers, billed["jane_invoice"], "100")
        client.post(f"{ADMIN}/payments/{p['id']}/void", headers=admin_headers, json={})
        assert client.get(f"{MINE}/payments/{p['id']}/receipt", headers=jane_headers).status_code == 404

    def test_unknown_receipt_is_404(self, client, jane_headers):
        missing = "00000000-0000-0000-0000-000000000000"
        assert client.get(f"{MINE}/payments/{missing}/receipt", headers=jane_headers).status_code == 404

    def test_staff_cannot_use_parent_receipt(self, client, admin_headers, auth_headers, billed):
        p = _pay(client, admin_headers, billed["jane_invoice"], "100")
        assert client.get(f"{MINE}/payments/{p['id']}/receipt", headers=auth_headers).status_code == 403
