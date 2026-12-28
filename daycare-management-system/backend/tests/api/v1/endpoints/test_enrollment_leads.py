# Enrollment CRM pipeline (#43, PR 2): public inquiry form, leads, stages, tours
# ============================================

import json
from datetime import date, datetime, timedelta

import pytest

from app.api.v1.endpoints.public import InquiryLimiter, TrialRequestLimiter
from app.core.config import settings
from app.models.enrollment_crm import AgeGroup, EmailLog, Lead, LeadEvent
from app.services import lead_service

API = settings.API_V1_PREFIX
PUB = f"{API}/public"
LEADS = f"{API}/leads"


@pytest.fixture(autouse=True)
def _reset_inquiry_limiter():
    InquiryLimiter.reset()
    TrialRequestLimiter.reset()
    yield
    InquiryLimiter.reset()
    TrialRequestLimiter.reset()


@pytest.fixture
def groups(db):
    infant = AgeGroup(name="Infant", min_age_months=0, max_age_months=15, licensed_capacity=4)
    toddler = AgeGroup(name="Toddler", min_age_months=15, max_age_months=36, licensed_capacity=8)
    db.add_all([infant, toddler])
    db.commit()
    return {"infant": infant, "toddler": toddler}


def _inquiry(**over):
    body = {
        "parent_first_name": "Jordan",
        "parent_last_name": "Lee",
        "email": "Jordan@Example.com",
        "phone": "312-555-0101",
        "heard_about": "Google",
        "children": [{
            "first_name": "Maya",
            "birth_date": (date.today() - timedelta(days=200)).isoformat(),
            "desired_start_date": (date.today() + timedelta(days=30)).isoformat(),
            "days_needed": ["mon", "wed", "fri"],
        }],
    }
    body.update(over)
    return body


def _make_lead(client, auth_headers, **over):
    body = {
        "parent_first_name": "Sam", "parent_last_name": "Rivera", "email": "sam@example.com", "source": "phone",
        "children": [{"first_name": "Leo", "birth_date": (date.today() - timedelta(days=500)).isoformat()}],
    }
    body.update(over)
    r = client.post(f"{LEADS}/", json=body, headers=auth_headers)
    assert r.status_code == 201, r.text
    return r.json()


class TestPublicInquiry:
    def test_submit_creates_lead_and_sends_email(self, client, db, groups):
        r = client.post(f"{PUB}/inquiries", json=_inquiry())
        assert r.status_code == 201, r.text
        assert "Thank you" in r.json()["message"]
        assert "id" not in r.json() and "status_token" not in r.text
        lead = db.query(Lead).one()
        assert lead.stage == "inquiry" and lead.source == "website" and lead.email == "jordan@example.com"
        assert lead.children[0].age_group_id == groups["infant"].id
        assert lead.children[0].days_needed == "mon,wed,fri"
        log = db.query(EmailLog).one()
        assert log.template_key == "inquiry_received" and log.to_email == "jordan@example.com"
        types = [e.type for e in db.query(LeadEvent).all()]
        assert "created" in types and "email" in types

    def test_age_group_uses_desired_start_date(self, client, db, groups):
        # 14 months today, 16 months at start: toddler
        born = date.today() - timedelta(days=14 * 30 + 5)
        start = date.today() + timedelta(days=70)
        client.post(f"{PUB}/inquiries", json=_inquiry(children=[{"first_name": "A", "birth_date": born.isoformat(), "desired_start_date": start.isoformat()}]))
        assert db.query(Lead).one().children[0].age_group_id == groups["toddler"].id

    def test_due_date_baby(self, client, db, groups):
        due = (date.today() + timedelta(days=60)).isoformat()
        r = client.post(f"{PUB}/inquiries", json=_inquiry(children=[{"first_name": "Baby", "due_date": due}]))
        assert r.status_code == 201
        assert db.query(Lead).one().children[0].age_group_id == groups["infant"].id

    def test_requires_birth_or_due_date(self, client):
        r = client.post(f"{PUB}/inquiries", json=_inquiry(children=[{"first_name": "X"}]))
        assert r.status_code == 422

    def test_future_birth_date_rejected(self, client):
        future = (date.today() + timedelta(days=5)).isoformat()
        assert client.post(f"{PUB}/inquiries", json=_inquiry(children=[{"first_name": "X", "birth_date": future}])).status_code == 422

    def test_honeypot_saves_nothing(self, client, db):
        r = client.post(f"{PUB}/inquiries", json=_inquiry(website="http://spam.example"))
        assert r.status_code == 201
        assert db.query(Lead).count() == 0 and db.query(EmailLog).count() == 0

    def test_rate_limited_per_ip(self, client):
        for _ in range(InquiryLimiter.max_per_window):
            assert client.post(f"{PUB}/inquiries", json=_inquiry()).status_code == 201
        assert client.post(f"{PUB}/inquiries", json=_inquiry()).status_code == 429

    def test_sibling_flag_sets_priority_and_note(self, client, db):
        client.post(f"{PUB}/inquiries", json=_inquiry(has_enrolled_sibling=True))
        lead = db.query(Lead).one()
        assert lead.priority_tier == "sibling"
        assert any(e.type == "note" for e in lead.events)

    def test_caps_children_and_message(self, client):
        many = [{"first_name": f"K{i}", "birth_date": "2025-01-01"} for i in range(6)]
        assert client.post(f"{PUB}/inquiries", json=_inquiry(children=many)).status_code == 422
        assert client.post(f"{PUB}/inquiries", json=_inquiry(message="x" * 2001)).status_code == 422

    def test_cross_origin_post_blocked(self, client):
        r = client.post(f"{PUB}/inquiries", json=_inquiry(), headers={"Origin": "https://evil.example"})
        assert r.status_code == 403

    def test_center_info(self, client, groups):
        r = client.get(f"{PUB}/center")
        assert r.status_code == 200
        assert r.json()["age_groups"] == ["Infant", "Toddler"]

    def test_trial_request_accepted(self, client):
        r = client.post(f"{PUB}/trial-requests", json={
            "name": "Pat Provider", "email": "pat@example.com",
            "program_name": "Pat's Day Care", "plan": "home",
        })
        assert r.status_code == 201
        assert "trial" in r.json()["message"].lower()

    def test_trial_request_rejects_bad_email(self, client):
        r = client.post(f"{PUB}/trial-requests", json={
            "name": "Pat Provider", "email": "not-an-email",
            "program_name": "Pat's Day Care", "plan": "center",
        })
        assert r.status_code == 422

    def test_public_router_has_only_expected_routes(self):
        from fastapi.routing import iter_route_contexts
        from app.main import app
        public = sorted(
            (sorted(r.methods)[0], r.path) for r in iter_route_contexts(app.routes)
            if (r.path or "").startswith(f"{API}/public")
        )
        assert public == [
            ("GET", f"{PUB}/center"),
            ("GET", f"{PUB}/waitlist-status/{{token}}"),
            ("POST", f"{PUB}/inquiries"),
            ("POST", f"{PUB}/trial-requests"),
            ("POST", f"{PUB}/waitlist-status/{{token}}/confirm"),
            ("POST", f"{PUB}/waitlist-status/{{token}}/offer"),
            ("POST", f"{PUB}/waitlist-status/{{token}}/withdraw"),
        ]


class TestLeadPipeline:
    def test_parent_and_anonymous_blocked(self, client):
        assert client.get(f"{LEADS}/").status_code in (401, 403)

    def test_staff_add_list_search(self, client, auth_headers, groups):
        _make_lead(client, auth_headers)
        client.post(f"{PUB}/inquiries", json=_inquiry())
        rows = client.get(f"{LEADS}/", headers=auth_headers).json()
        assert len(rows) == 2
        assert [r["parent_first_name"] for r in client.get(f"{LEADS}/", params={"q": "maya"}, headers=auth_headers).json()] == ["Jordan"]
        by_group = client.get(f"{LEADS}/", params={"age_group_id": str(groups["toddler"].id)}, headers=auth_headers).json()
        assert [r["parent_first_name"] for r in by_group] == ["Sam"]
        assert by_group[0]["children"][0]["age_group_name"] == "Toddler"

    def test_staff_lead_needs_contact(self, client, auth_headers):
        body = {"parent_first_name": "A", "parent_last_name": "B", "children": [{"first_name": "C", "birth_date": "2025-01-01"}]}
        assert client.post(f"{LEADS}/", json=body, headers=auth_headers).status_code == 422

    def test_stage_moves_and_waitlist_email(self, client, db, auth_headers, groups):
        lead = _make_lead(client, auth_headers)
        r = client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": "applied"}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["stage"] == "applied"
        r = client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": "waitlisted"}, headers=auth_headers)
        body = r.json()
        assert body["stage"] == "waitlisted" and body["waitlist_added_at"]
        assert db.query(EmailLog).filter(EmailLog.template_key == "waitlist_added").count() == 1
        # Leaving and rejoining keeps the original place in line and doesn't re-email
        first_added = body["waitlist_added_at"]
        client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": "applied"}, headers=auth_headers)
        again = client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": "waitlisted"}, headers=auth_headers).json()
        assert again["waitlist_added_at"] == first_added
        assert db.query(EmailLog).filter(EmailLog.template_key == "waitlist_added").count() == 1
        moves = [json.loads(e["detail"]) for e in again["events"] if e["type"] == "stage_changed"]
        assert moves[0] == {"from": "applied", "to": "waitlisted", "reason": None}

    def test_offered_and_enrolled_are_locked(self, client, auth_headers):
        lead = _make_lead(client, auth_headers)
        for stage in ("offered", "enrolled"):
            assert client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": stage}, headers=auth_headers).status_code == 422

    def test_cannot_move_enrolled_lead(self, client, db, auth_headers):
        lead = _make_lead(client, auth_headers)
        row = db.query(Lead).one()
        row.stage = "enrolled"
        db.commit()
        r = client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": "inquiry"}, headers=auth_headers)
        assert r.status_code == 409

    def test_lost_needs_reason_and_is_hidden(self, client, auth_headers):
        lead = _make_lead(client, auth_headers)
        assert client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": "lost"}, headers=auth_headers).status_code == 422
        r = client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": "lost", "lost_reason": "Chose another center"}, headers=auth_headers)
        assert r.json()["lost_reason"] == "Chose another center"
        assert client.get(f"{LEADS}/", headers=auth_headers).json() == []
        assert len(client.get(f"{LEADS}/", params={"include_closed": True}, headers=auth_headers).json()) == 1
        reopened = client.post(f"{LEADS}/{lead['id']}/stage", json={"stage": "inquiry"}, headers=auth_headers).json()
        assert reopened["lost_reason"] is None

    def test_priority_change_needs_reason_and_is_logged(self, client, auth_headers):
        lead = _make_lead(client, auth_headers)
        assert client.patch(f"{LEADS}/{lead['id']}", json={"priority_tier": "staff"}, headers=auth_headers).status_code == 422
        r = client.patch(f"{LEADS}/{lead['id']}", json={"priority_tier": "staff", "priority_reason": "Teacher's child"}, headers=auth_headers)
        assert r.json()["priority_tier"] == "staff"
        ev = next(e for e in r.json()["events"] if e["type"] == "priority_changed")
        assert json.loads(ev["detail"])["reason"] == "Teacher's child" and ev["actor_name"] == "Test User"

    def test_assign_must_be_staff(self, client, auth_headers, test_admin, test_parent):
        lead = _make_lead(client, auth_headers)
        ok = client.patch(f"{LEADS}/{lead['id']}", json={"assigned_to": str(test_admin.id)}, headers=auth_headers)
        assert ok.status_code == 200 and ok.json()["assigned_to"] == str(test_admin.id)
        import uuid
        bad = client.patch(f"{LEADS}/{lead['id']}", json={"assigned_to": str(uuid.uuid4())}, headers=auth_headers)
        assert bad.status_code == 422

    def test_notes(self, client, auth_headers):
        lead = _make_lead(client, auth_headers)
        r = client.post(f"{LEADS}/{lead['id']}/notes", json={"text": "Called, left voicemail"}, headers=auth_headers)
        assert r.status_code == 201
        assert json.loads(r.json()["events"][0]["detail"])["text"] == "Called, left voicemail"

    def test_child_edit_rematches_group_unless_overridden(self, client, auth_headers, groups):
        lead = _make_lead(client, auth_headers)
        cid = lead["children"][0]["id"]
        young = (date.today() - timedelta(days=60)).isoformat()
        r = client.patch(f"{LEADS}/{lead['id']}/children/{cid}", json={"birth_date": young}, headers=auth_headers)
        assert r.json()["children"][0]["age_group_name"] == "Infant"
        r = client.patch(f"{LEADS}/{lead['id']}/children/{cid}", json={"age_group_id": str(groups["toddler"].id)}, headers=auth_headers)
        assert r.json()["children"][0]["age_group_name"] == "Toddler"

    def test_unknown_lead_404(self, client, auth_headers):
        import uuid
        assert client.get(f"{LEADS}/{uuid.uuid4()}", headers=auth_headers).status_code == 404


class TestTours:
    def test_schedule_moves_inquiry_to_tour(self, client, auth_headers):
        lead = _make_lead(client, auth_headers)
        at = (datetime.utcnow() + timedelta(days=2)).replace(microsecond=0)
        r = client.post(f"{LEADS}/{lead['id']}/tour", json={"tour_at": at.isoformat()}, headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["stage"] == "tour" and r.json()["tour_at"].startswith(at.isoformat()[:16])

    def test_timezone_aware_time_stored_as_utc(self, client, db, auth_headers):
        lead = _make_lead(client, auth_headers)
        client.post(f"{LEADS}/{lead['id']}/tour", json={"tour_at": "2027-01-05T10:00:00-06:00"}, headers=auth_headers)
        assert db.query(Lead).one().tour_at == datetime(2027, 1, 5, 16, 0)

    def test_outcome_requires_tour(self, client, auth_headers):
        lead = _make_lead(client, auth_headers)
        assert client.post(f"{LEADS}/{lead['id']}/tour/outcome", json={"outcome": "attended"}, headers=auth_headers).status_code == 409
        client.post(f"{LEADS}/{lead['id']}/tour", json={"tour_at": "2027-01-05T16:00:00"}, headers=auth_headers)
        r = client.post(f"{LEADS}/{lead['id']}/tour/outcome", json={"outcome": "attended", "note": "Loved the toddler room"}, headers=auth_headers)
        assert r.json()["tour_outcome"] == "attended"

    def test_reminders_sent_once_in_window(self, client, db, auth_headers, admin_headers):
        soon = _make_lead(client, auth_headers, email="soon@example.com")
        later = _make_lead(client, auth_headers, email="later@example.com")
        now = datetime.utcnow()
        client.post(f"{LEADS}/{soon['id']}/tour", json={"tour_at": (now + timedelta(hours=24)).isoformat()}, headers=auth_headers)
        client.post(f"{LEADS}/{later['id']}/tour", json={"tour_at": (now + timedelta(days=4)).isoformat()}, headers=auth_headers)
        assert client.post(f"{LEADS}/tour-reminders/run", headers=auth_headers).status_code == 403
        assert client.post(f"{LEADS}/tour-reminders/run", headers=admin_headers).json() == {"sent": 1}
        assert client.post(f"{LEADS}/tour-reminders/run", headers=admin_headers).json() == {"sent": 0}
        sent = db.query(EmailLog).filter(EmailLog.template_key == "tour_reminder").all()
        assert [s.to_email for s in sent] == ["soon@example.com"]

    def test_local_time_format(self, monkeypatch):
        monkeypatch.setattr(settings, "CENTER_TIMEZONE", "America/Chicago")
        assert lead_service.format_local(datetime(2027, 1, 5, 16, 0)) == "Tuesday, January 5 at 10:00 AM"
