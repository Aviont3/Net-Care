# QR Check-in Code Tests (#34)
# ============================================

from datetime import date, time

import pytest

from app.core.config import settings
from app.core.security import get_password_hash
from app.models.daily_operations import Attendance
from app.models.user import User

BASE = f"{settings.API_V1_PREFIX}/checkin-codes"


@pytest.fixture
def parent_headers(client, db, test_parent):
    db.add(User(email=test_parent.email, password_hash=get_password_hash("parentpass1"),
                first_name="Jane", last_name="Johnson", role="parent", is_active=True))
    db.commit()
    r = client.post(f"{settings.API_V1_PREFIX}/auth/login", json={"email": test_parent.email, "password": "parentpass1"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


class TestCheckinCodes:
    def test_parent_gets_stable_code(self, client, parent_headers):
        first = client.get(f"{BASE}/me", headers=parent_headers)
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["qr_payload"] == "NETCARE:" + body["code"]
        assert len(body["code"]) >= 20
        assert client.get(f"{BASE}/me", headers=parent_headers).json()["code"] == body["code"]

    def test_staff_cannot_fetch_parent_code(self, client, auth_headers):
        assert client.get(f"{BASE}/me", headers=auth_headers).status_code == 403

    def test_scan_returns_family_with_status(self, client, db, parent_headers, auth_headers,
                                             test_child_with_parent, test_user):
        payload = client.get(f"{BASE}/me", headers=parent_headers).json()["qr_payload"]
        r = client.post(f"{BASE}/scan", json={"code": payload}, headers=auth_headers)
        assert r.status_code == 200, r.text
        fam = r.json()
        assert fam["parent_name"] == "Jane Johnson"
        assert [c["status"] for c in fam["children"]] == ["not_checked_in"]

        db.add(Attendance(child_id=test_child_with_parent.id, attendance_date=date.today(),
                          check_in_time=time(8, 0), check_in_by_name="Jane Johnson", recorded_by=test_user.id))
        db.commit()
        again = client.post(f"{BASE}/scan", json={"code": payload}, headers=auth_headers).json()
        assert again["children"][0]["status"] == "checked_in"
        assert again["children"][0]["attendance_id"]

    def test_unknown_code_is_404(self, client, auth_headers):
        r = client.post(f"{BASE}/scan", json={"code": "NETCARE:not-a-real-code-123"}, headers=auth_headers)
        assert r.status_code == 404

    def test_parent_cannot_scan(self, client, parent_headers):
        r = client.post(f"{BASE}/scan", json={"code": "NETCARE:whatever-code-1"}, headers=parent_headers)
        assert r.status_code == 403

    def test_admin_rotate_invalidates_old_code(self, client, parent_headers, admin_headers, auth_headers, test_parent):
        old = client.get(f"{BASE}/me", headers=parent_headers).json()["code"]
        staff_try = client.post(f"{BASE}/parents/{test_parent.id}/rotate", headers=auth_headers)
        assert staff_try.status_code == 403
        new = client.post(f"{BASE}/parents/{test_parent.id}/rotate", headers=admin_headers).json()["code"]
        assert new != old
        assert client.post(f"{BASE}/scan", json={"code": old}, headers=admin_headers).status_code == 404
        assert client.post(f"{BASE}/scan", json={"code": new}, headers=admin_headers).status_code == 200
