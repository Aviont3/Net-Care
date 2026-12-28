"""Forgotten passwords, parent invites and staff accounts."""
from datetime import datetime, timedelta

import pytest

from app.api.v1.endpoints import account_access
from app.core.config import settings
from app.models.user import User
from app.services import account_links

API = settings.API_V1_PREFIX
NEW_PASSWORD = "blue tractor picnic"


@pytest.fixture(autouse=True)
def clean_limits():
    for limiter in (account_access.ForgotIpLimiter, account_access.ForgotAccountLimiter, account_access.ResetIpLimiter):
        limiter.reset()


@pytest.fixture
def sent(monkeypatch):
    """Turn email on and collect the links that would go out."""
    out = []
    monkeypatch.setattr(settings, "EMAIL_BACKEND", "sendgrid")
    monkeypatch.setattr(account_links, "email_link", lambda bind, to, template, name, path: out.append((to, template, path)) or True)
    return out


def login(client, email, password):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def reset(client, path, password=NEW_PASSWORD):
    return client.post(f"{API}/auth/reset-password", json={"token": path.split("#")[1], "password": password})


def test_forgot_password_end_to_end(client, db, test_user, auth_headers, sent):
    r = client.post(f"{API}/auth/forgot-password", json={"email": test_user.email.upper()})
    assert r.status_code == 200
    (to, template, path), = sent
    assert (to, template) == (test_user.email, "password_reset")
    db.refresh(test_user)
    assert path.split("#")[1] not in test_user.reset_token_hash  # only a hash is kept

    assert reset(client, path).status_code == 204
    assert login(client, test_user.email, NEW_PASSWORD).status_code == 200
    assert reset(client, path, "another good phrase").status_code == 400  # works once
    # Sessions from before the reset have ended.
    assert client.get(f"{API}/children/", headers=auth_headers).status_code == 401


def test_forgot_password_does_not_reveal_accounts(client, test_user, sent):
    known = client.post(f"{API}/auth/forgot-password", json={"email": test_user.email})
    unknown = client.post(f"{API}/auth/forgot-password", json={"email": "nobody@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert len(sent) == 1


def test_forgot_password_is_limited_per_account(client, test_user, sent):
    for _ in range(5):
        assert client.post(f"{API}/auth/forgot-password", json={"email": test_user.email}).status_code == 200
    assert len(sent) == 3


def test_forgot_password_says_when_email_is_off(client, db, test_user):
    r = client.post(f"{API}/auth/forgot-password", json={"email": test_user.email})
    assert r.json() == {"email_enabled": False}
    db.refresh(test_user)
    assert test_user.reset_token_hash is None


def test_expired_link_and_weak_password(client, db, test_user, admin_headers):
    path = client.post(f"{API}/accounts/staff/{test_user.id}/reset-link", headers=admin_headers).json()["path"]
    weak = reset(client, path, "short")
    assert weak.status_code == 422 and "10 characters" in weak.json()["detail"]
    db.refresh(test_user)
    test_user.reset_token_expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    assert reset(client, path).status_code == 400


def test_reset_lifts_the_wrong_password_lockout(client, test_user, admin_headers):
    for _ in range(8):
        login(client, test_user.email, "wrong password")
    assert login(client, test_user.email, "wrong password").status_code == 429
    path = client.post(f"{API}/accounts/staff/{test_user.id}/reset-link", headers=admin_headers).json()["path"]
    assert reset(client, path).status_code == 204
    assert login(client, test_user.email, NEW_PASSWORD).status_code == 200


def test_admin_adds_and_turns_off_staff(client, db, admin_headers, test_admin):
    r = client.post(f"{API}/accounts/staff", headers=admin_headers,
                    json={"email": "New.Teacher@example.com", "first_name": " Ann ", "last_name": "Lee"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["kind"] == "setup" and body["emailed"] is False
    assert reset(client, body["path"]).status_code == 204
    assert login(client, "new.teacher@example.com", NEW_PASSWORD).status_code == 200

    again = client.post(f"{API}/accounts/staff", headers=admin_headers,
                        json={"email": "new.teacher@example.com", "first_name": "A", "last_name": "L"})
    assert again.status_code == 409

    staff_id = body["account"]["id"]
    off = client.patch(f"{API}/accounts/staff/{staff_id}", headers=admin_headers, json={"is_active": False})
    assert off.json()["is_active"] is False
    assert login(client, "new.teacher@example.com", NEW_PASSWORD).status_code == 403
    assert client.post(f"{API}/accounts/staff/{staff_id}/reset-link", headers=admin_headers).status_code == 409
    me = client.patch(f"{API}/accounts/staff/{test_admin.id}", headers=admin_headers, json={"is_active": False})
    assert me.status_code == 400


def test_parent_invite_then_reset(client, db, admin_headers, test_parent):
    url = f"{API}/accounts/parents/{test_parent.id}/link"
    first = client.post(url, headers=admin_headers).json()
    second = client.post(url, headers=admin_headers).json()
    assert second["kind"] == "invite"

    def activate(path):
        return client.post(f"{API}/auth/parent/activate",
                           json={"invite_code": path.split("#")[1], "password": NEW_PASSWORD})

    assert activate(first["path"]).status_code == 404  # replaced by the newer invite
    db.refresh(test_parent)
    test_parent.invite_expires_at = datetime.utcnow() - timedelta(minutes=1)
    db.commit()
    assert activate(second["path"]).status_code == 400
    test_parent.invite_expires_at = None
    db.commit()
    assert activate(second["path"]).status_code == 400  # older invites had no end date
    third = client.post(url, headers=admin_headers).json()
    assert activate(third["path"]).status_code == 201
    assert login(client, test_parent.email, NEW_PASSWORD).status_code == 200
    assert client.post(url, headers=admin_headers).json()["kind"] == "reset"
    listed = client.get(f"{API}/parents/", headers=admin_headers)
    assert listed.json()[0]["has_portal_account"] is True
    assert "invite_code" not in listed.text


def test_only_admins_manage_accounts(client, db, auth_headers, test_user, test_parent):
    assert client.get(f"{API}/accounts/staff", headers=auth_headers).status_code == 403
    assert client.post(f"{API}/accounts/staff", headers=auth_headers,
                       json={"email": "x@example.com", "first_name": "X", "last_name": "Y"}).status_code == 403
    assert client.patch(f"{API}/accounts/staff/{test_user.id}", headers=auth_headers, json={"is_active": False}).status_code == 403
    assert client.post(f"{API}/accounts/staff/{test_user.id}/reset-link", headers=auth_headers).status_code == 403
    assert client.post(f"{API}/accounts/parents/{test_parent.id}/link", headers=auth_headers).status_code == 403
    assert db.query(User).filter(User.email == "x@example.com").count() == 0
