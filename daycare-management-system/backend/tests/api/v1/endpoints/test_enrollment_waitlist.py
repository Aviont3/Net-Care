# Enrollment CRM waitlist (#43, PR 3): ranking, spot offers, parent status page, daily job
# ============================================

import json
from datetime import date, datetime, timedelta
from uuid import UUID

import pytest

from app.api.v1.endpoints.public import InquiryLimiter, StatusLimiter
from app.core.config import settings
from app.models.child import Child
from app.models.enrollment_crm import AgeGroup, EmailLog, Lead, LeadEvent, WaitlistOffer
from app.services import waitlist_service

API = settings.API_V1_PREFIX
PUB = f"{API}/public"
LEADS = f"{API}/leads"
WL = f"{API}/waitlist"


@pytest.fixture(autouse=True)
def _reset_limiters():
    InquiryLimiter.reset()
    StatusLimiter.reset()
    yield
    InquiryLimiter.reset()
    StatusLimiter.reset()


@pytest.fixture
def groups(db):
    infant = AgeGroup(name="Infant", min_age_months=0, max_age_months=15, licensed_capacity=4)
    toddler = AgeGroup(name="Toddler", min_age_months=15, max_age_months=36, licensed_capacity=8)
    db.add_all([infant, toddler])
    db.commit()
    return {"infant": infant, "toddler": toddler}


def _waitlisted(client, db, headers, last, *, tier="standard", joined_days_ago=10, child="Kid", age_days=200):
    r = client.post(f"{LEADS}/", headers=headers, json={
        "parent_first_name": "Pat", "parent_last_name": last, "email": f"{last.lower()}@example.com",
        "source": "phone", "priority_tier": tier,
        "children": [{"first_name": child, "birth_date": (date.today() - timedelta(days=age_days)).isoformat()}],
    })
    assert r.status_code == 201, r.text
    lead_id = r.json()["id"]
    r = client.post(f"{LEADS}/{lead_id}/stage", json={"stage": "waitlisted"}, headers=headers)
    assert r.status_code == 200, r.text
    lead = db.query(Lead).filter(Lead.id == UUID(r.json()["id"])).one()
    lead.waitlist_added_at = datetime.utcnow() - timedelta(days=joined_days_ago)
    lead.stage_changed_at = lead.waitlist_added_at
    db.commit()
    return lead


def _offer(client, headers, lead, **over):
    body = {
        "lead_id": str(lead.id), "lead_child_id": str(lead.children[0].id),
        "start_date": (date.today() + timedelta(days=7)).isoformat(),
    }
    body.update(over)
    return client.post(f"{WL}/offers", json=body, headers=headers)


def _infant_row(client, headers):
    return next(g for g in client.get(f"{WL}/", headers=headers).json() if g["age_group_name"] == "Infant")


def _events(db, lead):
    return [e.type for e in db.query(LeadEvent).filter(LeadEvent.lead_id == lead.id).all()]


class TestRanking:
    def test_priority_then_join_date(self, client, db, auth_headers, groups):
        _waitlisted(client, db, auth_headers, "Early", joined_days_ago=40)
        _waitlisted(client, db, auth_headers, "Sibling", tier="sibling", joined_days_ago=1)
        _waitlisted(client, db, auth_headers, "Staffkid", tier="staff", joined_days_ago=5)
        _waitlisted(client, db, auth_headers, "Late", joined_days_ago=2)
        _waitlisted(client, db, auth_headers, "Big", age_days=700)  # toddler
        row = _infant_row(client, auth_headers)
        assert [e["parent_name"].split()[1] for e in row["entries"]] == ["Sibling", "Staffkid", "Early", "Late"]
        assert [e["position"] for e in row["entries"]] == [1, 2, 3, 4]
        assert row["licensed_capacity"] == 4 and row["open_spots"] == 4 and row["held_spots"] == 0

    def test_children_without_group_listed_last(self, client, db, auth_headers, groups):
        _waitlisted(client, db, auth_headers, "Old", age_days=365 * 6)
        result = client.get(f"{WL}/", headers=auth_headers).json()
        assert result[-1]["age_group_name"] == "No age group"
        assert result[-1]["entries"][0]["parent_name"] == "Pat Old"

    def test_anonymous_blocked(self, client):
        assert client.get(f"{WL}/").status_code in (401, 403)

    def test_capacity_ignores_withdrawn_children(self, client, db, auth_headers, groups):
        on = date.today()
        db.add(Child(first_name="Left", last_name="T", date_of_birth=on - timedelta(days=100),
                     enrollment_date=on - timedelta(days=50), withdrawal_date=on - timedelta(days=1)))
        db.add(Child(first_name="Here", last_name="T", date_of_birth=on - timedelta(days=100),
                     enrollment_date=on - timedelta(days=50)))
        db.commit()
        assert _infant_row(client, auth_headers)["enrolled_count"] == 1


class TestOffers:
    def test_staff_cannot_offer(self, client, db, auth_headers, groups):
        lead = _waitlisted(client, db, auth_headers, "A")
        assert _offer(client, auth_headers, lead).status_code == 403

    def test_admin_offers_spot(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        r = _offer(client, admin_headers, lead, respond_days=2, note="Room 2")
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["status"] == "open" and body["age_group_name"] == "Infant" and body["child_first_name"] == "Kid"
        db.refresh(lead)
        assert lead.stage == "offered"
        assert db.query(EmailLog).filter(EmailLog.template_key == "spot_offered").count() == 1
        assert {"offer_made", "stage_changed"} <= set(_events(db, lead))
        row = _infant_row(client, admin_headers)
        assert row["held_spots"] == 1 and row["open_spots"] == 3 and row["entries"] == []
        cap = next(g for g in client.get(f"{API}/age-groups/capacity", headers=admin_headers).json() if g["name"] == "Infant")
        assert cap["held_spots"] == 1 and cap["open_spots"] == 3
        detail = client.get(f"{LEADS}/{lead.id}", headers=admin_headers).json()
        assert detail["offers"][0]["id"] == body["id"]
        # Deadline is 11:59 PM center time, 2 days out
        expires = datetime.fromisoformat(body["expires_at"])
        assert timedelta(days=1) < expires - datetime.utcnow() < timedelta(days=3, hours=6)

    def test_out_of_order_needs_reason(self, client, db, admin_headers, groups):
        _waitlisted(client, db, admin_headers, "First", joined_days_ago=30)
        second = _waitlisted(client, db, admin_headers, "Second", joined_days_ago=5)
        r = _offer(client, admin_headers, second)
        assert r.status_code == 409 and "1 family is ahead" in r.json()["detail"]
        r = _offer(client, admin_headers, second, skip_reason="First family needs Mon-Wed only; spot is full-time")
        assert r.status_code == 201, r.text
        event = db.query(LeadEvent).filter(LeadEvent.lead_id == second.id, LeadEvent.type == "offer_out_of_order").one()
        assert json.loads(event.detail)["skipped"] == ["First (Kid)"]

    def test_no_open_spot(self, client, db, admin_headers, groups):
        groups["infant"].licensed_capacity = 1
        db.commit()
        a = _waitlisted(client, db, admin_headers, "A", joined_days_ago=20)
        b = _waitlisted(client, db, admin_headers, "B", joined_days_ago=10)
        assert _offer(client, admin_headers, a).status_code == 201
        r = _offer(client, admin_headers, b)
        assert r.status_code == 409 and "No open spot in Infant" in r.json()["detail"]

    def test_guards(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        past = _offer(client, admin_headers, lead, start_date=(date.today() - timedelta(days=1)).isoformat())
        assert past.status_code == 409
        assert _offer(client, admin_headers, lead, respond_days=30).status_code == 422
        assert _offer(client, admin_headers, lead).status_code == 201
        again = _offer(client, admin_headers, lead)
        assert again.status_code == 409  # no longer waitlisted / already has an offer
        # Offered families can't be dragged to another stage
        r = client.post(f"{LEADS}/{lead.id}/stage", json={"stage": "applied"}, headers=admin_headers)
        assert r.status_code == 409

    def test_only_waitlisted_families(self, client, db, admin_headers, groups):
        r = client.post(f"{LEADS}/", headers=admin_headers, json={
            "parent_first_name": "N", "parent_last_name": "W", "email": "nw@example.com",
            "children": [{"first_name": "K", "birth_date": (date.today() - timedelta(days=100)).isoformat()}],
        })
        lead = db.query(Lead).filter(Lead.id == UUID(r.json()["id"])).one()
        r = _offer(client, admin_headers, lead)
        assert r.status_code == 409 and "waitlist" in r.json()["detail"]

    def test_staff_records_phone_answer(self, client, db, admin_headers, auth_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        offer_id = _offer(client, admin_headers, lead).json()["id"]
        r = client.post(f"{WL}/offers/{offer_id}/respond", json={"action": "accept", "note": "Called"}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["status"] == "accepted"
        db.refresh(lead)
        assert lead.stage == "offered"  # stays until enrolled in PR 4
        assert _infant_row(client, admin_headers)["held_spots"] == 1
        open_and_accepted = client.get(f"{WL}/offers", headers=auth_headers).json()
        assert [o["status"] for o in open_and_accepted] == ["accepted"]

    def test_withdraw_keeps_place(self, client, db, admin_headers, auth_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A", joined_days_ago=50)
        joined = lead.waitlist_added_at
        offer_id = _offer(client, admin_headers, lead).json()["id"]
        assert client.post(f"{WL}/offers/{offer_id}/withdraw", json={"reason": "x"}, headers=auth_headers).status_code == 403
        r = client.post(f"{WL}/offers/{offer_id}/withdraw", json={"reason": "Licensing visit moved ratio"}, headers=admin_headers)
        assert r.status_code == 200 and r.json()["status"] == "withdrawn"
        db.refresh(lead)
        assert lead.stage == "waitlisted" and lead.waitlist_added_at == joined
        assert _infant_row(client, admin_headers)["held_spots"] == 0


class TestParentStatusPage:
    def test_shows_position_and_offer(self, client, db, admin_headers, groups):
        _waitlisted(client, db, admin_headers, "Ahead", joined_days_ago=30)
        lead = _waitlisted(client, db, admin_headers, "Mine", joined_days_ago=5, child="Ava")
        r = client.get(f"{PUB}/waitlist-status/{lead.status_token}")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["stage_label"] == "On the waitlist" and body["parent_first_name"] == "Pat"
        assert body["children"] == [{"first_name": "Ava", "age_group_name": "Infant", "position": 2, "waitlist_size": 2}]
        assert body["can_confirm"] and body["can_withdraw"] and body["offer"] is None
        assert "Mine" not in r.text and "@" not in r.text  # no last name or email on the page

        _offer(client, admin_headers, lead, skip_reason="Ahead family moved away")
        body = client.get(f"{PUB}/waitlist-status/{lead.status_token}").json()
        assert body["stage"] == "offered" and body["offer"]["status"] == "open"
        assert body["offer"]["child_first_name"] == "Ava" and " at " in body["offer"]["expires_label"]

    def test_parent_accepts(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        _offer(client, admin_headers, lead)
        r = client.post(f"{PUB}/waitlist-status/{lead.status_token}/offer", json={"action": "accept"})
        assert r.status_code == 200, r.text
        assert r.json()["offer"]["status"] == "accepted"
        event = db.query(LeadEvent).filter(LeadEvent.lead_id == lead.id, LeadEvent.type == "offer_accepted").one()
        assert json.loads(event.detail)["by"] == "parent" and event.actor_id is None
        again = client.post(f"{PUB}/waitlist-status/{lead.status_token}/offer", json={"action": "decline"})
        assert again.status_code == 409

    def test_decline_and_stay_goes_to_back(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A", joined_days_ago=60)
        _waitlisted(client, db, admin_headers, "B", joined_days_ago=10)
        _offer(client, admin_headers, lead)
        r = client.post(f"{PUB}/waitlist-status/{lead.status_token}/offer",
                        json={"action": "decline", "keep_on_waitlist": True})
        assert r.status_code == 200
        assert r.json()["stage"] == "waitlisted" and r.json()["children"][0]["position"] == 2

    def test_decline_and_leave(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        _offer(client, admin_headers, lead)
        r = client.post(f"{PUB}/waitlist-status/{lead.status_token}/offer",
                        json={"action": "decline", "keep_on_waitlist": False})
        assert r.json()["stage"] == "lost" and not r.json()["can_withdraw"]
        db.refresh(lead)
        assert lead.lost_reason == "Declined the offered spot"

    def test_confirm_and_withdraw(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        r = client.post(f"{PUB}/waitlist-status/{lead.status_token}/confirm")
        assert r.status_code == 200 and r.json()["interest_confirmed_at"]
        _offer(client, admin_headers, lead)
        r = client.post(f"{PUB}/waitlist-status/{lead.status_token}/withdraw", json={"reason": "Moved to Ohio"})
        assert r.status_code == 200 and r.json()["stage"] == "lost"
        db.refresh(lead)
        assert lead.lost_reason == "Parent withdrew: Moved to Ohio"
        assert db.query(WaitlistOffer).one().status == "declined"
        assert client.post(f"{PUB}/waitlist-status/{lead.status_token}/withdraw", json={}).status_code == 409
        assert client.post(f"{PUB}/waitlist-status/{lead.status_token}/confirm").status_code == 409

    def test_bad_tokens(self, client, db, admin_headers, groups):
        _waitlisted(client, db, admin_headers, "A")
        assert client.get(f"{PUB}/waitlist-status/{'x' * 43}").status_code == 404
        assert client.get(f"{PUB}/waitlist-status/short").status_code == 404
        assert client.post(f"{PUB}/waitlist-status/{'x' * 43}/confirm").status_code == 404

    def test_rate_limited(self, client):
        StatusLimiter.max_per_window = 3
        try:
            codes = [client.get(f"{PUB}/waitlist-status/{'y' * 43}").status_code for _ in range(4)]
        finally:
            StatusLimiter.max_per_window = 60
        assert codes == [404, 404, 404, 429]

    def test_expired_offer_closes_on_view(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        _offer(client, admin_headers, lead)
        offer = db.query(WaitlistOffer).one()
        offer.expires_at = datetime.utcnow() - timedelta(minutes=1)
        db.commit()
        body = client.get(f"{PUB}/waitlist-status/{lead.status_token}").json()
        assert body["stage"] == "waitlisted" and body["offer"] is None
        db.refresh(offer)
        assert offer.status == "expired"


class TestDailyJob:
    def test_expires_offers_to_back_of_line(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A", joined_days_ago=60)
        _offer(client, admin_headers, lead, respond_days=1)
        later = datetime.utcnow() + timedelta(days=3)
        result = waitlist_service.run_daily(db, later)
        assert result["offers_expired"] == 1
        db.refresh(lead)
        assert lead.stage == "waitlisted" and lead.waitlist_added_at == later
        assert db.query(WaitlistOffer).one().status == "expired"
        assert waitlist_service.run_daily(db, later)["offers_expired"] == 0

    def test_expiring_reminder_once(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        _offer(client, admin_headers, lead, respond_days=3)
        offer = db.query(WaitlistOffer).one()
        at = offer.expires_at - timedelta(hours=20)
        assert waitlist_service.send_expiring_reminders(db, at) == 1
        assert waitlist_service.send_expiring_reminders(db, at) == 0
        assert db.query(EmailLog).filter(EmailLog.template_key == "offer_expiring").count() == 1

    def test_no_expiring_reminder_for_fresh_offer(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        _offer(client, admin_headers, lead, respond_days=1)
        assert waitlist_service.send_expiring_reminders(db, datetime.utcnow() + timedelta(hours=1)) == 0

    def test_monthly_checkin(self, client, db, admin_headers, groups):
        old = _waitlisted(client, db, admin_headers, "Old", joined_days_ago=31)
        _waitlisted(client, db, admin_headers, "New", joined_days_ago=3)
        at = datetime.utcnow()
        assert waitlist_service.send_waitlist_checkins(db, at) == 1
        assert waitlist_service.send_waitlist_checkins(db, at) == 0
        db.refresh(old)
        assert old.last_checkin_sent_at == at
        logs = db.query(EmailLog).filter(EmailLog.template_key == "waitlist_checkin").all()
        assert [l.to_email for l in logs] == ["old@example.com"]
        assert waitlist_service.send_waitlist_checkins(db, at + timedelta(days=31)) == 2

    def test_admin_runs_job(self, client, admin_headers, auth_headers):
        assert client.post(f"{WL}/run-daily", headers=auth_headers).status_code == 403
        r = client.post(f"{WL}/run-daily", headers=admin_headers)
        assert r.status_code == 200
        assert r.json() == {"offers_expired": 0, "expiring_reminders": 0, "waitlist_checkins": 0, "tour_reminders": 0}

    def test_scheduler_off_by_default(self):
        from app.services import enrollment_scheduler
        assert settings.ENROLLMENT_SCHEDULER_ENABLED is False
        assert not enrollment_scheduler.is_running()


def _family(child_first="Kid", offer_id=None, start=None):
    body = {
        "guardians": [{"first_name": "Pat", "last_name": "A", "email": "a@example.com", "phone_primary": "312-555-0100",
                       "is_primary_contact": True}],
        "children": [{"first_name": child_first, "last_name": "A",
                      "date_of_birth": (date.today() - timedelta(days=200)).isoformat(),
                      "enrollment_date": (start or date.today() + timedelta(days=7)).isoformat(),
                      "guardian_relationships": [{"guardian_index": 0, "relationship_type": "mother", "is_primary": True}]}],
        "emergency_contacts": [
            {"name": "Ann A", "relationship_type": "aunt", "phone_primary": "312-555-0101", "priority_order": 1},
            {"name": "Ben A", "relationship_type": "uncle", "phone_primary": "312-555-0102", "priority_order": 2},
        ],
    }
    if offer_id:
        body["from_offer_id"] = offer_id
    return body


class TestEnrollFromOffer:
    def test_accepted_offer_enrolls_family(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        offer_id = _offer(client, admin_headers, lead).json()["id"]
        client.post(f"{WL}/offers/{offer_id}/respond", json={"action": "accept"}, headers=admin_headers)
        r = client.post(f"{API}/enrollment/family", json=_family(offer_id=offer_id), headers=admin_headers)
        assert r.status_code == 201, r.text
        child_id = r.json()["children"][0]["id"]
        db.expire_all()
        offer = db.query(WaitlistOffer).one()
        assert offer.status == "enrolled" and str(offer.child.converted_child_id) == child_id
        assert offer.lead.stage == "enrolled"
        assert db.query(EmailLog).filter(EmailLog.template_key == "welcome_enrolled").count() == 1
        assert "enrolled" in _events(db, lead)
        # No longer held by an offer, and the status page shows Enrolled
        assert _infant_row(client, admin_headers)["held_spots"] == 0
        status = client.get(f"{PUB}/waitlist-status/{offer.lead.status_token}").json()
        assert status["stage_label"] == "Enrolled" and not status["can_withdraw"]

    def test_open_offer_must_be_accepted_first(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        offer_id = _offer(client, admin_headers, lead).json()["id"]
        r = client.post(f"{API}/enrollment/family", json=_family(offer_id=offer_id), headers=admin_headers)
        assert r.status_code == 409 and "accepted" in r.json()["detail"]
        assert db.query(Child).count() == 0

    def test_offer_enrolls_only_once(self, client, db, admin_headers, groups):
        lead = _waitlisted(client, db, admin_headers, "A")
        offer_id = _offer(client, admin_headers, lead).json()["id"]
        client.post(f"{WL}/offers/{offer_id}/respond", json={"action": "accept"}, headers=admin_headers)
        assert client.post(f"{API}/enrollment/family", json=_family(offer_id=offer_id), headers=admin_headers).status_code == 201
        again = client.post(f"{API}/enrollment/family", json=_family(offer_id=offer_id), headers=admin_headers)
        assert again.status_code == 409
        assert db.query(Child).count() == 1

    def test_unknown_offer(self, client, admin_headers):
        r = client.post(f"{API}/enrollment/family", json=_family(offer_id="00000000-0000-0000-0000-000000000000"),
                        headers=admin_headers)
        assert r.status_code == 404

    def test_plain_enrollment_unchanged(self, client, db, admin_headers):
        assert client.post(f"{API}/enrollment/family", json=_family(), headers=admin_headers).status_code == 201
        assert db.query(EmailLog).count() == 0
