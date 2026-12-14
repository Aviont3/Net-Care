# Staff Credential Expiration Alerts & Clearance Tests
# ============================================

from datetime import date, timedelta

from fastapi import status

from app.core.config import settings
from app.core.security import get_password_hash
from app.models.compliance import StaffCredential
from app.models.compliance_monitoring import ComplianceAlert
from app.models.user import User
from app.services.credential_compliance import (
    credential_state,
    generate_credential_alerts,
    refresh_expired_flags,
    staff_clearance,
    warning_window,
)

TODAY = date(2026, 12, 14)
BASE = f"{settings.API_V1_PREFIX}/compliance"


def make_user(db, email, role="staff", first="Sam", last="Rivera", active=True):
    user = User(
        email=email,
        password_hash=get_password_hash("x-pass-123"),
        first_name=first,
        last_name=last,
        role=role,
        is_active=active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def add_cred(db, user, ctype, expires_in_days=None, issued_days_ago=300, is_expired=False):
    cred = StaffCredential(
        user_id=user.id,
        credential_type=ctype,
        issue_date=TODAY - timedelta(days=issued_days_ago),
        expiration_date=None if expires_in_days is None else TODAY + timedelta(days=expires_in_days),
        is_verified=True,
        is_expired=is_expired,
    )
    db.add(cred)
    db.commit()
    db.refresh(cred)
    return cred


def give_all_required(db, user, days=400):
    for ctype in ("Background Check", "CPR", "First Aid"):
        add_cred(db, user, ctype, expires_in_days=days)


def open_alerts(db):
    return db.query(ComplianceAlert).filter(ComplianceAlert.is_resolved == False).all()  # noqa: E712


class TestWarningWindows:
    def test_windows(self):
        assert warning_window(120) is None
        assert warning_window(90) == 90
        assert warning_window(61) == 90
        assert warning_window(60) == 60
        assert warning_window(31) == 60
        assert warning_window(30) == 30
        assert warning_window(0) == 30

    def test_state_of_credential_without_expiration(self, db):
        user = make_user(db, "a@x.com")
        cred = add_cred(db, user, "Mandated Reporter", expires_in_days=None)
        st = credential_state(cred, TODAY)
        assert st.status == "current" and st.window is None

    def test_state_expired(self, db):
        user = make_user(db, "a@x.com")
        cred = add_cred(db, user, "CPR", expires_in_days=-1)
        assert credential_state(cred, TODAY).status == "expired"


class TestRefreshExpiredFlags:
    def test_stale_flag_is_corrected_both_ways(self, db):
        user = make_user(db, "a@x.com")
        lapsed = add_cred(db, user, "CPR", expires_in_days=-5, is_expired=False)
        renewed_date = add_cred(db, user, "First Aid", expires_in_days=100, is_expired=True)

        assert refresh_expired_flags(db, TODAY) == 2
        db.refresh(lapsed)
        db.refresh(renewed_date)
        assert lapsed.is_expired is True
        assert renewed_date.is_expired is False
        assert refresh_expired_flags(db, TODAY) == 0


class TestStaffClearance:
    def test_cleared(self, db):
        user = make_user(db, "a@x.com")
        give_all_required(db, user)
        [row] = staff_clearance(db, TODAY)
        assert row["clearance"] == "cleared"
        assert row["missing_required"] == [] and row["expired"] == []

    def test_missing_background_check_is_not_cleared(self, db):
        user = make_user(db, "a@x.com")
        add_cred(db, user, "CPR", 400)
        add_cred(db, user, "First Aid", 400)
        [row] = staff_clearance(db, TODAY)
        assert row["clearance"] == "not_cleared"
        assert row["missing_required"] == ["Background Check"]

    def test_expired_background_check_is_not_cleared(self, db):
        user = make_user(db, "a@x.com")
        give_all_required(db, user)
        db.query(StaffCredential).filter(
            StaffCredential.credential_type == "Background Check"
        ).update({"expiration_date": TODAY - timedelta(days=1)})
        db.commit()
        [row] = staff_clearance(db, TODAY)
        assert row["clearance"] == "not_cleared"
        assert row["expired"] == ["Background Check"]

    def test_renewal_supersedes_expired_credential(self, db):
        user = make_user(db, "a@x.com")
        give_all_required(db, user)
        add_cred(db, user, "Background Check", expires_in_days=-30, issued_days_ago=800)
        [row] = staff_clearance(db, TODAY)
        assert row["clearance"] == "cleared"

    def test_expired_cpr_needs_action(self, db):
        user = make_user(db, "a@x.com")
        add_cred(db, user, "Background Check", 400)
        add_cred(db, user, "First Aid", 400)
        add_cred(db, user, "CPR", -2)
        [row] = staff_clearance(db, TODAY)
        assert row["clearance"] == "action_needed"

    def test_expiring_lists_window(self, db):
        user = make_user(db, "a@x.com")
        add_cred(db, user, "Background Check", 45)
        add_cred(db, user, "CPR", 400)
        add_cred(db, user, "First Aid", 400)
        [row] = staff_clearance(db, TODAY)
        assert row["clearance"] == "expiring"
        assert row["expiring"][0]["credential_type"] == "Background Check"
        assert row["expiring"][0]["window"] == 60
        assert row["next_expiration_date"] == (TODAY + timedelta(days=45)).isoformat()

    def test_parents_and_inactive_staff_are_excluded(self, db):
        make_user(db, "p@x.com", role="parent")
        make_user(db, "gone@x.com", active=False)
        staff = make_user(db, "a@x.com")
        give_all_required(db, staff)
        rows = staff_clearance(db, TODAY)
        assert [r["user_id"] for r in rows] == [str(staff.id)]


class TestGenerateCredentialAlerts:
    def test_creates_alerts_with_severity_by_window(self, db):
        user = make_user(db, "a@x.com", first="Dana", last="Lee")
        add_cred(db, user, "Background Check", 80)   # 90-day window
        add_cred(db, user, "CPR", 50)                # 60-day window
        add_cred(db, user, "First Aid", 10)          # 30-day window
        add_cred(db, user, "TB Test", -3)            # expired, not required

        summary = generate_credential_alerts(db, TODAY)
        assert summary["alerts_created"] == 4

        by_desc = {a.description.split("'s ")[1].split(" ")[0]: a for a in open_alerts(db)}
        severities = sorted((a.alert_type, a.severity) for a in open_alerts(db))
        assert severities == [
            ("expired_credential", "high"),
            ("expiring_credential", "high"),
            ("expiring_credential", "low"),
            ("expiring_credential", "medium"),
        ]
        assert by_desc["Background"].due_date == TODAY + timedelta(days=80)
        assert "Dana Lee" in by_desc["Background"].description

    def test_missing_required_credentials_alert(self, db):
        make_user(db, "a@x.com")
        generate_credential_alerts(db, TODAY)
        alerts = open_alerts(db)
        assert sorted(a.description.split(" is missing ")[1] for a in alerts) == [
            "Background Check", "CPR", "First Aid",
        ]
        bg = [a for a in alerts if a.description.endswith("Background Check")][0]
        assert bg.severity == "critical" and bg.entity_type == "staff"

    def test_rerun_does_not_duplicate(self, db):
        user = make_user(db, "a@x.com")
        add_cred(db, user, "Background Check", 20)
        generate_credential_alerts(db, TODAY)
        first = len(open_alerts(db))
        summary = generate_credential_alerts(db, TODAY)
        assert summary["alerts_created"] == 0
        assert summary["alerts_updated"] == 0
        assert len(open_alerts(db)) == first

    def test_alert_escalates_as_expiry_approaches(self, db):
        user = make_user(db, "a@x.com")
        add_cred(db, user, "CPR", 400)
        add_cred(db, user, "First Aid", 400)
        add_cred(db, user, "Background Check", 55)  # 60-day window

        generate_credential_alerts(db, TODAY)
        [alert] = open_alerts(db)
        assert alert.severity == "medium"

        summary = generate_credential_alerts(db, TODAY + timedelta(days=30))  # 25 days left
        assert summary["alerts_updated"] == 1
        [alert] = open_alerts(db)
        assert alert.severity == "high"

        generate_credential_alerts(db, TODAY + timedelta(days=56))  # 1 day past
        alerts = open_alerts(db)
        assert len(alerts) == 1
        assert alerts[0].alert_type == "expired_credential"
        assert alerts[0].severity == "critical"
        assert "not cleared to work" in alerts[0].description

    def test_renewal_resolves_alert(self, db):
        user = make_user(db, "a@x.com")
        add_cred(db, user, "CPR", 400)
        add_cred(db, user, "First Aid", 400)
        add_cred(db, user, "Background Check", -10, issued_days_ago=700)
        generate_credential_alerts(db, TODAY)
        assert len(open_alerts(db)) == 1

        add_cred(db, user, "Background Check", 700, issued_days_ago=0)
        summary = generate_credential_alerts(db, TODAY)
        assert summary["alerts_resolved"] == 1
        assert open_alerts(db) == []

    def test_deactivated_staff_alerts_resolve(self, db):
        user = make_user(db, "a@x.com")
        generate_credential_alerts(db, TODAY)
        assert len(open_alerts(db)) == 3
        user.is_active = False
        db.commit()
        generate_credential_alerts(db, TODAY)
        assert open_alerts(db) == []

    def test_other_alert_types_are_left_alone(self, db):
        other = ComplianceAlert(
            alert_type="missing_immunization", entity_type="child",
            entity_id=make_user(db, "a@x.com").id, description="Flu shot missing",
            severity="medium", is_resolved=False,
        )
        db.add(other)
        db.commit()
        generate_credential_alerts(db, TODAY)
        db.refresh(other)
        assert other.is_resolved is False


class TestCredentialEndpoints:
    def test_create_credential_with_is_expired_in_body(self, client, auth_headers, test_user):
        """Sending is_expired used to crash with a 500."""
        response = client.post(
            f"{BASE}/staff-credentials/",
            headers=auth_headers,
            json={
                "user_id": str(test_user.id),
                "credential_type": "Background Check",
                "issue_date": "2020-01-01",
                "expiration_date": "2021-01-01",
                "is_expired": False,
            },
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.json()["is_expired"] is True

    def test_update_ignores_client_is_expired(self, client, auth_headers, test_user, db):
        cred = StaffCredential(
            user_id=test_user.id, credential_type="CPR",
            issue_date=date.today(), expiration_date=date.today() + timedelta(days=365),
        )
        db.add(cred)
        db.commit()
        response = client.put(
            f"{BASE}/staff-credentials/{cred.id}",
            headers=auth_headers,
            json={"is_expired": True},
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["is_expired"] is False

    def test_expired_list_catches_stale_flag(self, client, auth_headers, test_user, db):
        db.add(StaffCredential(
            user_id=test_user.id, credential_type="Background Check",
            issue_date=date.today() - timedelta(days=800),
            expiration_date=date.today() - timedelta(days=3),
            is_expired=False,
        ))
        db.commit()
        response = client.get(f"{BASE}/staff-credentials/expired/list", headers=auth_headers)
        assert response.status_code == status.HTTP_200_OK
        assert [r["credential_type"] for r in response.json()] == ["Background Check"]

    def test_clearance_endpoint(self, client, auth_headers, test_user):
        response = client.get(f"{BASE}/staff-credentials/clearance", headers=auth_headers)
        assert response.status_code == status.HTTP_200_OK
        rows = {r["user_id"]: r for r in response.json()}
        assert rows[str(test_user.id)]["clearance"] == "not_cleared"

    def test_credential_check_requires_admin(self, client, auth_headers):
        response = client.post(f"{BASE}/alerts/credential-check", headers=auth_headers)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_credential_check_as_admin(self, client, admin_headers, test_admin):
        response = client.post(f"{BASE}/alerts/credential-check", headers=admin_headers)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["staff_checked"] == 1
        assert body["alerts_created"] == 3

        alerts = client.get(f"{BASE}/alerts/", params={"is_resolved": False}, headers=admin_headers)
        assert alerts.status_code == status.HTTP_200_OK
        assert len(alerts.json()) == 3
