# Custody-first access tests (#26)
# ============================================

import time as _time
from datetime import date, datetime

import pytest

from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token, get_password_hash
from app.models.audit import AuditLog
from app.models.child import Child, ChildParent, Parent
from app.models.user import User

API = settings.API_V1_PREFIX


def _hdr(email):
    return {"Authorization": f"Bearer {create_access_token({'sub': email})}"}


@pytest.fixture
def fam(db):
    pu = User(email="dad@example.com", password_hash=get_password_hash("pw123456"), first_name="Sam",
              last_name="Ray", role="parent", is_active=True)
    db.add(pu)
    db.flush()
    kid = Child(first_name="Zoe", last_name="Ray", date_of_birth=date(2021, 5, 1), enrollment_date=date(2024, 1, 1),
                is_active=True)
    dad = Parent(first_name="Sam", last_name="Ray", phone_primary="555-0101", user_id=pu.id, checkin_code="dadcode123")
    db.add_all([kid, dad])
    db.flush()
    link = ChildParent(child_id=kid.id, parent_id=dad.id, relationship_type="father")
    db.add(link)
    db.commit()
    return dict(user=pu, kid=kid, dad=dad, link=link)


def _patch(client, headers, link, **body):
    return client.patch(f"{API}/custody/links/{link.id}", headers=headers, json=body)


def test_director_revokes_access_with_audit_and_signout(client, db, fam, admin_headers, test_admin):
    old_token = _hdr(fam["user"].email)
    assert client.get(f"{API}/parent/children", headers=old_token).status_code == 200
    _time.sleep(0.01)

    r = _patch(client, admin_headers, fam["link"], access_level="revoked", reason="Court order 2026-DR-114")
    assert r.status_code == 200, r.text
    assert r.json()["guardian"]["access_level"] == "revoked"

    # Old session is dead everywhere
    assert client.get(f"{API}/parent/children", headers=old_token).status_code == 401
    # A fresh login sees no child at all, and the child's pages are 404
    _time.sleep(0.01)
    new_token = _hdr(fam["user"].email)
    assert client.get(f"{API}/parent/children", headers=new_token).json() == []
    assert client.get(f"{API}/parent/children/{fam['kid'].id}/reports", headers=new_token).status_code == 404

    entry = db.query(AuditLog).one()
    assert entry.action == "custody_change" and entry.reason == "Court order 2026-DR-114"
    assert '"revoked"' in entry.new_value and entry.actor_id == test_admin.id

    hist = client.get(f"{API}/custody/children/{fam['kid'].id}/history", headers=admin_headers).json()
    assert hist[0]["after"] == {"access_level": "revoked"} and hist[0]["before"] == {"access_level": "full"}


def test_refresh_token_also_revoked(client, db, fam, admin_headers):
    refresh = create_refresh_token({"sub": fam["user"].email})
    _time.sleep(0.01)
    _patch(client, admin_headers, fam["link"], can_pickup=False, reason="Pickup list updated")
    r = client.post(f"{API}/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code == 401


def test_only_director_can_change_or_see_notes(client, fam, auth_headers, admin_headers):
    assert _patch(client, auth_headers, fam["link"], access_level="restricted", reason="trying").status_code == 403
    assert _patch(client, admin_headers, fam["link"], custody_notes="Order on file", reason="Note added").status_code == 200
    staff_view = client.get(f"{API}/custody/children/{fam['kid'].id}", headers=auth_headers).json()["guardians"][0]
    assert "custody_notes" not in staff_view
    director_view = client.get(f"{API}/custody/children/{fam['kid'].id}", headers=admin_headers).json()["guardians"][0]
    assert director_view["custody_notes"] == "Order on file"
    assert client.get(f"{API}/custody/children/{fam['kid'].id}/history", headers=auth_headers).status_code == 403


def test_reason_and_level_validated(client, fam, admin_headers):
    assert _patch(client, admin_headers, fam["link"], access_level="revoked").status_code == 422
    assert _patch(client, admin_headers, fam["link"], access_level="banned", reason="bad level").status_code == 422


def test_restricted_guardian_keeps_portal_but_kiosk_alerts(client, db, fam, admin_headers, auth_headers):
    _patch(client, admin_headers, fam["link"], access_level="restricted", reason="Supervised visits only")
    _time.sleep(0.01)
    assert len(client.get(f"{API}/parent/children", headers=_hdr(fam["user"].email)).json()) == 1
    scan = client.post(f"{API}/checkin-codes/scan", headers=auth_headers, json={"code": "dadcode123"})
    assert scan.status_code == 200, scan.text
    child = scan.json()["children"][0]
    assert child["pickup_allowed"] is False and "not authorized for pickup" in child["alert"]


def test_full_guardian_has_no_alert(client, fam, auth_headers):
    child = client.post(f"{API}/checkin-codes/scan", headers=auth_headers, json={"code": "dadcode123"}).json()["children"][0]
    assert child["pickup_allowed"] is True and child["alert"] is None


def test_noop_change_writes_no_audit(client, db, fam, admin_headers):
    r = _patch(client, admin_headers, fam["link"], access_level="full", reason="No change really")
    assert r.json()["changed"] is False
    assert db.query(AuditLog).count() == 0
