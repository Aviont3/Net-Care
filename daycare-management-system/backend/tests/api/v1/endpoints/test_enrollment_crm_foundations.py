# Enrollment CRM foundations (#43, PR 1): age groups, capacity, email templates
# ============================================

from datetime import date

import pytest

from app.core.config import settings
from app.models.child import Child
from app.models.enrollment_crm import EmailLog
from app.services import email_service

AG = f"{settings.API_V1_PREFIX}/age-groups"
ET = f"{settings.API_V1_PREFIX}/email-templates"

INFANT = {"name": "Infant", "min_age_months": 0, "max_age_months": 15, "licensed_capacity": 4}
TODDLER = {"name": "Toddler", "min_age_months": 15, "max_age_months": 24, "licensed_capacity": 6}


def _child(db, first, dob, active=True):
    c = Child(first_name=first, last_name="Test", date_of_birth=dob, enrollment_date=date(2026, 1, 1), is_active=active)
    db.add(c)
    db.commit()
    return c


class TestAgeGroups:
    def test_admin_creates_and_lists(self, client, admin_headers, auth_headers):
        r = client.post(f"{AG}/", json=INFANT, headers=admin_headers)
        assert r.status_code == 201, r.text
        names = [g["name"] for g in client.get(f"{AG}/", headers=auth_headers).json()]
        assert names == ["Infant"]

    def test_staff_cannot_manage(self, client, auth_headers):
        assert client.post(f"{AG}/", json=INFANT, headers=auth_headers).status_code == 403

    def test_rejects_bad_range(self, client, admin_headers):
        body = {**INFANT, "min_age_months": 15, "max_age_months": 10}
        assert client.post(f"{AG}/", json=body, headers=admin_headers).status_code == 422

    def test_rejects_overlap(self, client, admin_headers):
        client.post(f"{AG}/", json=INFANT, headers=admin_headers)
        body = {**TODDLER, "min_age_months": 12}
        r = client.post(f"{AG}/", json=body, headers=admin_headers)
        assert r.status_code == 409 and "Infant" in r.json()["detail"]

    def test_adjacent_groups_allowed(self, client, admin_headers):
        assert client.post(f"{AG}/", json=INFANT, headers=admin_headers).status_code == 201
        assert client.post(f"{AG}/", json=TODDLER, headers=admin_headers).status_code == 201

    def test_update_and_deactivate(self, client, admin_headers):
        gid = client.post(f"{AG}/", json=INFANT, headers=admin_headers).json()["id"]
        r = client.put(f"{AG}/{gid}", json={"licensed_capacity": 8}, headers=admin_headers)
        assert r.status_code == 200 and r.json()["licensed_capacity"] == 8
        bad = client.put(f"{AG}/{gid}", json={"max_age_months": 0}, headers=admin_headers)
        assert bad.status_code == 422
        assert client.delete(f"{AG}/{gid}", headers=admin_headers).status_code == 204
        assert client.get(f"{AG}/", headers=admin_headers).json() == []
        hidden = client.get(f"{AG}/", params={"include_inactive": True}, headers=admin_headers).json()
        assert [g["id"] for g in hidden] == [gid]

    def test_capacity_counts_active_children_by_age(self, client, db, admin_headers, auth_headers):
        client.post(f"{AG}/", json=INFANT, headers=admin_headers)
        client.post(f"{AG}/", json=TODDLER, headers=admin_headers)
        on = date(2026, 12, 14)
        _child(db, "Baby", date(2026, 6, 1))        # 6 months: infant
        _child(db, "Edge", date(2025, 9, 14))       # exactly 15 months: toddler
        _child(db, "Almost", date(2025, 9, 15))     # 14 months: infant
        _child(db, "Gone", date(2026, 5, 1), active=False)
        _child(db, "Big", date(2022, 1, 1))         # no group
        rows = {g["name"]: g for g in client.get(f"{AG}/capacity", params={"on": on.isoformat()}, headers=auth_headers).json()}
        assert rows["Infant"]["enrolled_count"] == 2 and rows["Infant"]["open_spots"] == 2
        assert rows["Toddler"]["enrolled_count"] == 1 and rows["Toddler"]["open_spots"] == 5

    def test_capacity_never_negative(self, client, db, admin_headers):
        client.post(f"{AG}/", json={**INFANT, "licensed_capacity": 1}, headers=admin_headers)
        _child(db, "A", date(2026, 6, 1))
        _child(db, "B", date(2026, 7, 1))
        row = client.get(f"{AG}/capacity", params={"on": "2026-12-14"}, headers=admin_headers).json()[0]
        assert row["enrolled_count"] == 2 and row["open_spots"] == 0


class TestEmailTemplates:
    def test_defaults_seeded_once(self, client, admin_headers):
        first = client.get(f"{ET}/", headers=admin_headers).json()
        keys = [t["key"] for t in first]
        assert keys == list(email_service.EMAIL_TEMPLATE_DEFAULTS)
        assert len(client.get(f"{ET}/", headers=admin_headers).json()) == len(keys)
        assert "parent_first_name" in first[0]["placeholders"]

    def test_staff_cannot_read_templates(self, client, auth_headers):
        assert client.get(f"{ET}/", headers=auth_headers).status_code == 403

    def test_edit_preview_and_reset(self, client, admin_headers):
        r = client.put(f"{ET}/inquiry_received", json={"subject": "Hello {{parent_first_name}}"}, headers=admin_headers)
        assert r.status_code == 200
        p = client.get(f"{ET}/inquiry_received/preview", headers=admin_headers).json()
        assert p["subject"] == "Hello Jordan"
        reset = client.post(f"{ET}/inquiry_received/reset", headers=admin_headers).json()
        assert reset["subject"] == email_service.EMAIL_TEMPLATE_DEFAULTS["inquiry_received"]["subject"]

    def test_rejects_unknown_placeholder(self, client, admin_headers):
        r = client.put(f"{ET}/tour_reminder", json={"body": "Hi {{ssn}}"}, headers=admin_headers)
        assert r.status_code == 422 and "ssn" in r.json()["detail"]

    def test_unknown_template_404(self, client, admin_headers):
        assert client.get(f"{ET}/nope/preview", headers=admin_headers).status_code == 404

    def test_test_send_only_to_own_address(self, client, db, admin_headers, test_admin):
        bad = client.post(f"{ET}/spot_offered/test", json={"to_email": "someone@else.com"}, headers=admin_headers)
        assert bad.status_code == 400
        ok = client.post(f"{ET}/spot_offered/test", json={"to_email": test_admin.email}, headers=admin_headers)
        assert ok.status_code == 200 and ok.json()["status"] == "logged"
        log = db.query(EmailLog).one()
        assert log.template_key == "spot_offered" and log.backend == "console"


class TestEmailService:
    def test_render_fills_and_blanks(self):
        assert email_service.render("Hi {{ a }} {{b}}!", {"a": "X"}) == "Hi X !"

    def test_subject_cannot_inject_headers(self, db):
        email = email_service.render_template(db, "inquiry_received", {"center_name": "A\r\nBcc: evil@x.com"})
        assert "\n" not in email.subject and "\r" not in email.subject

    def test_disabled_template_is_skipped(self, db):
        email_service.ensure_default_templates(db)
        from app.models.enrollment_crm import EmailTemplate
        db.query(EmailTemplate).filter(EmailTemplate.key == "waitlist_checkin").update({"is_active": False})
        db.commit()
        assert email_service.send_email(db, "p@example.com", "waitlist_checkin", {}).status == "skipped"
        assert db.query(EmailLog).count() == 0

    def test_delivery_failure_is_logged_not_raised(self, db, monkeypatch):
        monkeypatch.setattr(settings, "EMAIL_BACKEND", "sendgrid")

        def boom(to, email):
            raise RuntimeError("provider down")

        monkeypatch.setattr(email_service, "_send_sendgrid", boom)
        result = email_service.send_email(db, "p@example.com", "inquiry_received", {"parent_first_name": "Jo"})
        assert result.status == "failed" and "provider down" in result.error
        assert db.query(EmailLog).one().status == "failed"

    def test_unknown_key_raises(self, db):
        with pytest.raises(ValueError):
            email_service.render_template(db, "nope", {})
