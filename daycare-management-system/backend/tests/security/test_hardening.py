# Security hardening tests (2026-12 review)
# ============================================
# Each test is the misuse it blocks, written from the outsider's side.

import io
import uuid
from datetime import date, datetime, timedelta

import pytest
from PIL import Image

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.audit import AuditLog
from app.models.child import AuthorizedPickup, Child, ChildParent, Parent
from app.models.compliance import StaffCredential
from app.models.compliance_monitoring import ComplianceAlert
from app.models.daily_operations import Activity, Attendance
from app.models.user import User

API = settings.API_V1_PREFIX
GOOD_PW = "maple-Tractor-91"


@pytest.fixture
def family(db):
    """A child with one guardian in good standing and one whose access was revoked."""
    kid = Child(first_name="Zoe", last_name="Ray", date_of_birth=date(2021, 5, 1),
                enrollment_date=date(2024, 1, 1), is_active=True)
    mom = Parent(first_name="Ana", last_name="Ray", phone_primary="555-0100")
    user = User(email="sam@example.com", password_hash=get_password_hash(GOOD_PW), first_name="Sam",
                last_name="Ray", role="parent", is_active=True)
    db.add_all([kid, mom, user])
    db.flush()
    dad = Parent(first_name="Sam", last_name="Ray", phone_primary="555-0101", user_id=user.id)
    db.add(dad)
    db.flush()
    ok = ChildParent(child_id=kid.id, parent_id=mom.id, relationship_type="mother")
    revoked = ChildParent(child_id=kid.id, parent_id=dad.id, relationship_type="father", access_level="revoked",
                          can_pickup=False, has_custody=False)
    db.add_all([ok, revoked])
    db.commit()
    return dict(kid=kid, mom=mom, dad=dad, user=user, ok=ok, revoked=revoked)


def _login(client, email, password):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- Sessions ----------

def test_revoked_admin_token_cannot_create_accounts(client, db, test_admin):
    token = create_access_token({"sub": test_admin.email})
    test_admin.sessions_valid_after = datetime.utcnow() + timedelta(seconds=1)
    db.commit()
    r = client.post(f"{API}/auth/register", headers=_bearer(token), json={
        "email": "backdoor@example.com", "password": GOOD_PW, "first_name": "B", "last_name": "D", "role": "admin"})
    assert r.status_code == 401
    assert client.get(f"{API}/auth/me", headers=_bearer(token)).status_code == 401


def test_stolen_refresh_token_reuse_ends_the_session(client, db, test_user):
    from app.models.user_session import UserSession

    first = _login(client, test_user.email, "testpass123").json()
    second = client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]}).json()
    # A quick repeat (two tabs) is tolerated and continues the same session.
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 200

    db.query(UserSession).update({"rotated_at": datetime.utcnow() - timedelta(minutes=5)})
    db.commit()
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": first["refresh_token"]}).status_code == 401
    # The whole session is over, including the newest tokens.
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": second["refresh_token"]}).status_code == 401
    assert client.get(f"{API}/auth/me", headers=_bearer(second["access_token"])).status_code == 401


def test_logout_ends_the_session_on_the_server(client, test_user):
    t = _login(client, test_user.email, "testpass123").json()
    assert client.post(f"{API}/auth/logout", json={"refresh_token": t["refresh_token"]}).status_code == 204
    assert client.get(f"{API}/auth/me", headers=_bearer(t["access_token"])).status_code == 401
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401
    # Junk is accepted quietly: signing out never fails.
    assert client.post(f"{API}/auth/logout", json={"refresh_token": "junk"}).status_code == 204


# ---------- Guessing passwords ----------

def test_password_guessing_from_many_addresses_is_stopped(client, test_user, monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_IP_HEADER", "X-Real-IP")
    codes = [client.post(f"{API}/auth/login", headers={"X-Real-IP": f"10.0.{i // 250}.{i % 250}"},
                         json={"email": test_user.email, "password": f"guess{i}"}).status_code for i in range(40)]
    assert 429 in codes


def test_forwarded_for_header_does_not_reset_the_login_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_IP_HEADER", "X-Real-IP")
    codes = [client.post(f"{API}/auth/login", headers={"X-Real-IP": "9.9.9.9", "X-Forwarded-For": f"10.1.1.{i}"},
                         json={"email": f"nobody{i}@example.com", "password": "x"}).status_code for i in range(40)]
    assert 429 in codes


def test_ordinary_traffic_does_not_block_sign_in(client, test_user):
    for _ in range(60):
        client.get(f"{API}/public/center")
    assert _login(client, test_user.email, "testpass123").status_code == 200


def test_very_long_password_is_a_failed_login_not_a_crash(client, test_user):
    assert _login(client, test_user.email, "x" * 500).status_code == 401


@pytest.mark.parametrize("password", ["short1", "password123", "newperson2026", "x" * 80])
def test_weak_passwords_refused(client, admin_headers, password):
    r = client.post(f"{API}/auth/register", headers=admin_headers, json={
        "email": "newperson@example.com", "password": password, "first_name": "N", "last_name": "P", "role": "staff"})
    assert r.status_code == 422


def test_kiosk_exit_checks_the_signed_in_password(client, auth_headers):
    url = f"{API}/auth/verify-password"
    assert client.post(url, json={"password": "testpass123"}).status_code == 401
    assert client.post(url, headers=auth_headers, json={"password": "testpass123"}).status_code == 204
    codes = [client.post(url, headers=auth_headers, json={"password": f"{i:04d}"}).status_code for i in range(12)]
    assert codes[0] == 403 and codes[-1] == 429


# ---------- Production settings ----------

def test_production_refuses_a_public_or_short_signing_key():
    from app.core.startup_checks import check_settings

    prod = dict(ENVIRONMENT="production", DATABASE_URL="sqlite://", OPENAI_API_KEY="x", SENDGRID_API_KEY="x")
    make = lambda **kw: type(settings)(_env_file=None, **{**prod, **kw})  # noqa: E731
    for bad in ("your-secret-key-here-minimum-32-characters", "short"):
        with pytest.raises(RuntimeError):
            check_settings(make(SECRET_KEY=bad))
    check_settings(make(SECRET_KEY=uuid.uuid4().hex * 2, REFRESH_SECRET_KEY=uuid.uuid4().hex * 2))
    check_settings(make(SECRET_KEY="short", ENVIRONMENT="development"))


def test_first_admin_setup_needs_the_setup_token_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    body = {"email": "me@example.com", "password": GOOD_PW, "first_name": "A", "last_name": "B"}
    assert client.post(f"{API}/auth/setup", json=body).status_code == 403
    monkeypatch.setattr(settings, "SETUP_TOKEN", "a-long-setup-token-value")
    assert client.post(f"{API}/auth/setup", json=body, headers={"X-Setup-Token": "wrong"}).status_code == 403
    ok = client.post(f"{API}/auth/setup", json=body, headers={"X-Setup-Token": "a-long-setup-token-value"})
    assert ok.status_code == 201


def test_published_demo_password_cannot_sign_in_in_production(client, db, monkeypatch):
    db.add(User(email="demo@example.com", password_hash=get_password_hash("admin123"), first_name="A",
                last_name="U", role="admin", is_active=True))
    db.commit()
    assert _login(client, "demo@example.com", "admin123").status_code == 200
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert _login(client, "demo@example.com", "admin123").status_code == 403


# ---------- Custody ----------

def test_staff_cannot_change_custody_through_the_family_record(client, db, family, auth_headers):
    rel = f"{API}/parents/relationships"
    link = family["revoked"].id
    assert client.put(f"{rel}/{link}", headers=auth_headers, json={"can_pickup": True}).status_code == 403
    assert client.delete(f"{rel}/{link}", headers=auth_headers).status_code == 403
    r = client.post(f"{rel}/", headers=auth_headers, json={
        "child_id": str(family["kid"].id), "parent_id": str(family["dad"].id), "relationship_type": "father"})
    assert r.status_code == 403
    # Details that grant nothing are still editable by staff.
    assert client.put(f"{rel}/{link}", headers=auth_headers, json={"relationship_type": "stepfather"}).status_code == 200


def test_admin_custody_changes_are_audited_and_sign_the_guardian_out(client, db, family, admin_headers):
    rel = f"{API}/parents/relationships"
    assert client.put(f"{rel}/{family['revoked'].id}", headers=admin_headers, json={"can_pickup": True}).status_code == 200
    db.refresh(family["user"])
    assert family["user"].sessions_valid_after is not None
    assert client.delete(f"{rel}/{family['revoked'].id}", headers=admin_headers).status_code == 204
    actions = {a.action for a in db.query(AuditLog).all()}
    assert {"custody_change", "guardian_unlinked"} <= actions


def test_revoked_guardian_cannot_be_recorded_as_the_pickup(client, db, family, auth_headers, test_user):
    a = Attendance(child_id=family["kid"].id, attendance_date=date.today(), check_in_time=datetime.now().time(),
                   check_in_by_name="Ana Ray", recorded_by=test_user.id)
    db.add(a)
    db.commit()
    url = f"{API}/attendance/{a.id}/check-out"
    r = client.patch(url, headers=auth_headers, json={"check_out_time": "17:00:00", "check_out_by_name": " sam  RAY "})
    assert r.status_code == 403 and "DO NOT RELEASE" in r.json()["detail"]
    ok = client.patch(url, headers=auth_headers, json={"check_out_time": "17:00:00", "check_out_by_name": "Ana Ray"})
    assert ok.status_code == 200


def test_pickup_verification_needs_the_whole_name(client, db, family, auth_headers):
    db.add_all([
        AuthorizedPickup(child_id=family["kid"].id, name="Grace Hill", relationship_type="aunt", phone="555"),
        AuthorizedPickup(child_id=family["kid"].id, name="Sam Ray", relationship_type="father", phone="555"),
    ])
    db.commit()
    ask = lambda n: client.get(f"{API}/authorized-pickup/verify/{family['kid'].id}/{n}", headers=auth_headers).json()  # noqa: E731
    assert ask("grace hill")["authorized"] is True
    for name in ("a", "%25", "Grace", "Sam Ray"):
        assert ask(name)["authorized"] is False, name


def test_revoked_guardian_cannot_be_added_to_the_pickup_list(client, db, family, auth_headers):
    body = {"child_id": str(family["kid"].id), "name": "Sam Ray", "relationship_type": "father", "phone": "555"}
    assert client.post(f"{API}/authorized-pickup/", headers=auth_headers, json=body).status_code == 409
    r = client.post(f"{API}/authorized-pickup/", headers=auth_headers, json={**body, "name": "Grace Hill"})
    assert r.status_code == 201
    renamed = client.put(f"{API}/authorized-pickup/{r.json()['id']}", headers=auth_headers, json={"name": "Sam Ray"})
    assert renamed.status_code == 409
    assert db.query(AuditLog).filter(AuditLog.action == "pickup_list_change").count() == 1


# ---------- Staff limits ----------

def test_staff_cannot_verify_their_own_background_check(client, db, auth_headers, admin_headers, test_user, test_admin):
    url = f"{API}/compliance/staff-credentials"
    body = {"user_id": str(test_user.id), "credential_type": "Background Check",
            "issue_date": "2026-01-01", "is_verified": True}
    mine = client.post(f"{url}/", headers=auth_headers, json=body)
    assert mine.status_code == 201 and mine.json()["is_verified"] is False
    cid = mine.json()["id"]
    assert client.patch(f"{url}/{cid}/verify", headers=auth_headers).status_code == 403
    assert client.put(f"{url}/{cid}", headers=auth_headers, json={"is_verified": True}).json()["is_verified"] is False
    assert client.patch(f"{url}/{cid}/verify", headers=admin_headers).json()["is_verified"] is True
    # Changing a verified record sends it back for review.
    changed = client.put(f"{url}/{cid}", headers=auth_headers, json={"expiration_date": "2099-01-01"})
    assert changed.json()["is_verified"] is False


def test_staff_cannot_see_or_edit_a_colleagues_credentials(client, db, auth_headers, test_admin):
    c = StaffCredential(user_id=test_admin.id, credential_type="Background Check", issue_date=date(2026, 1, 1),
                        is_verified=True)
    db.add(c)
    db.commit()
    url = f"{API}/compliance/staff-credentials"
    assert client.get(f"{url}/{c.id}", headers=auth_headers).status_code == 403
    assert client.get(f"{url}/user/{test_admin.id}", headers=auth_headers).status_code == 403
    assert client.put(f"{url}/{c.id}", headers=auth_headers, json={"is_verified": False}).status_code == 403
    assert client.get(f"{url}/", headers=auth_headers).json() == []


def test_staff_cannot_dismiss_an_alert_about_their_own_access(client, db, auth_headers, admin_headers, test_user):
    from app.services.access_monitor import BULK

    a = ComplianceAlert(alert_type=BULK, entity_type="staff", entity_id=test_user.id, description="Opened 40 records",
                        due_date=date.today(), severity="high")
    db.add(a)
    db.commit()
    assert client.get(f"{API}/compliance/alerts/", headers=auth_headers).json() == []
    assert client.patch(f"{API}/compliance/alerts/{a.id}/resolve", headers=auth_headers).status_code == 403
    assert client.patch(f"{API}/compliance/alerts/{a.id}/resolve", headers=admin_headers).status_code == 200


# ---------- Data from outside ----------

def test_spreadsheet_formulas_are_defused_in_exports():
    from app.services.csv_safety import csv_safe

    for bad in ('=HYPERLINK("http://x","y")', "+cmd|' /C calc'!A0", "-2+3+cmd", "@SUM(A1)", "\t=1+1", "\r=1"):
        assert csv_safe(bad) == "'" + bad
    for fine in ("Zoe", "", "+1 (773) 555-0101", "-12.50", 7, None, "a=b"):
        assert csv_safe(fine) == fine


def test_export_zip_uses_the_guard(client, db, admin_headers):
    import zipfile

    db.add(Parent(first_name="=1+1", last_name="Ray", phone_primary="+1 773 555 0101"))
    db.commit()
    r = client.get(f"{API}/data-export/full", headers=admin_headers)
    text = zipfile.ZipFile(io.BytesIO(r.content)).read("parents.csv").decode()
    assert "'=1+1" in text and "'+1 773" not in text


@pytest.mark.parametrize("name", ["Win a prize http://evil.example", "visit www.evil.example", "a\nb", "evil.example/x"])
def test_public_inquiry_cannot_be_used_to_email_links_to_strangers(client, name):
    body = {"parent_first_name": name, "parent_last_name": "L", "email": "victim@example.com",
            "children": [{"first_name": "Kid", "birth_date": "2024-01-01"}]}
    assert client.post(f"{API}/public/inquiries", json=body).status_code == 422
    body["parent_first_name"] = "Mary-Jo St. Clair"
    body["children"][0]["first_name"] = name
    assert client.post(f"{API}/public/inquiries", json=body).status_code == 422


def _activity(db, child, user):
    a = Activity(child_id=child.id, activity_date=date.today(), activity_time=datetime.now(), activity_type="play",
                 activity_name="Blocks", logged_by=user.id)
    db.add(a)
    db.commit()
    return a


def test_upload_must_really_be_a_photo(client, db, auth_headers, test_user, test_child):
    a = _activity(db, test_child, test_user)
    r = client.post(f"{API}/activities/{a.id}/photo", headers=auth_headers,
                    files={"file": ("x.jpg", b"<html><script>alert(1)</script>", "image/jpeg")})
    assert r.status_code == 400


def test_photo_location_data_is_removed(client, db, auth_headers, test_user, test_child, tmp_path):
    from app.services import media, storage

    storage.set_storage(storage.LocalStorage(str(tmp_path)))
    try:
        img, exif, buf = Image.new("RGB", (40, 20), "red"), Image.Exif(), io.BytesIO()
        exif.get_ifd(0x8825)[1] = "N"
        exif[0x010F] = "PhoneMaker"
        img.save(buf, "JPEG", exif=exif)
        assert b"PhoneMaker" in buf.getvalue()
        a = _activity(db, test_child, test_user)
        r = client.post(f"{API}/activities/{a.id}/photo", headers=auth_headers,
                        files={"file": ("x.jpg", buf.getvalue(), "image/jpeg")})
        assert r.status_code == 200, r.text
        db.refresh(a)
        saved = storage.get_storage().read(media.stored_path(a.photo_url))
        assert b"PhoneMaker" not in saved and not Image.open(io.BytesIO(saved)).getexif()
    finally:
        storage.set_storage(None)
