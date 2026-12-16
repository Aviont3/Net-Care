# Parent communication (#39): school info, absences, center calendar,
# alerts and the center inbox.
# ============================================

from datetime import date, datetime, time, timedelta

import pytest

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.child import Child, ChildParent, Parent
from app.models.communication import Announcement, ChildAbsence
from app.models.daily_operations import Activity
from app.models.enrollment_crm import EmailLog
from app.models.user import User

API = settings.API_V1_PREFIX


def _headers(user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


def _user(db, email, role, first="Pat"):
    u = User(email=email, password_hash=get_password_hash("password123"), first_name=first,
             last_name="Tester", role=role, is_active=True)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _family(db, surname, user=None, access_level="full", email=None):
    child = Child(first_name="Kid" + surname, last_name=surname, date_of_birth=date(2018, 3, 1),
                  enrollment_date=date(2024, 1, 10), is_active=True)
    parent = Parent(first_name="Pat", last_name=surname, email=email or (user.email if user else None),
                    phone_primary="555-0100", user_id=user.id if user else None)
    db.add_all([child, parent])
    db.flush()
    db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type="mother", access_level=access_level))
    db.commit()
    return child, parent


@pytest.fixture
def world(db):
    admin = _user(db, "director@example.com", "admin", "Dana")
    staff = _user(db, "teacher@example.com", "staff", "Mia")
    pa = _user(db, "parent.a@example.com", "parent")
    pb = _user(db, "parent.b@example.com", "parent")
    prev = _user(db, "revoked@example.com", "parent")
    child_a, parent_a = _family(db, "Alpha", pa)
    child_b, parent_b = _family(db, "Bravo", pb)
    # A second guardian for child A whose access was revoked.
    parent_r = Parent(first_name="Rev", last_name="Alpha", email=prev.email, phone_primary="555-0199", user_id=prev.id)
    db.add(parent_r)
    db.flush()
    db.add(ChildParent(child_id=child_a.id, parent_id=parent_r.id, relationship_type="father", access_level="revoked"))
    db.commit()
    return dict(admin=admin, staff=staff, pa=pa, pb=pb, prev=prev, child_a=child_a, child_b=child_b,
                parent_a=parent_a, parent_b=parent_b, parent_r=parent_r)


def _next_weekday(offset=1):
    d = date.today() + timedelta(days=offset)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


# ── School info ──────────────────────────────────────────────────────────

class TestSchoolInfo:
    def test_staff_saves_school_info_and_parent_sees_it(self, client, world):
        r = client.put(f"{API}/children/{world['child_a'].id}", headers=_headers(world["staff"]), json={
            "school_name": "Lincoln Elementary", "school_grade": "2nd", "school_teacher": "Ms. Rivera",
            "school_dismissal_time": "15:10", "school_transport": "daycare_van",
        })
        assert r.status_code == 200, r.text
        assert r.json()["school_name"] == "Lincoln Elementary"
        kids = client.get(f"{API}/parent/children", headers=_headers(world["pa"])).json()
        assert kids[0]["school"]["school_teacher"] == "Ms. Rivera"
        assert kids[0]["school"]["school_dismissal_time"] == "15:10"

    def test_full_access_parent_updates_school(self, client, world):
        r = client.put(f"{API}/parent/children/{world['child_a'].id}/school", headers=_headers(world["pa"]),
                       json={"school_name": "Oak Park Middle", "school_grade": "6th"})
        assert r.status_code == 200, r.text
        assert r.json()["school_grade"] == "6th"

    def test_parent_cannot_touch_another_familys_school(self, client, world):
        r = client.put(f"{API}/parent/children/{world['child_b'].id}/school", headers=_headers(world["pa"]),
                       json={"school_name": "X"})
        assert r.status_code == 403

    def test_restricted_guardian_cannot_edit_school(self, client, db, world):
        link = db.query(ChildParent).filter(ChildParent.parent_id == world["parent_a"].id).first()
        link.access_level = "restricted"
        db.commit()
        r = client.put(f"{API}/parent/children/{world['child_a'].id}/school", headers=_headers(world["pa"]),
                       json={"school_name": "X"})
        assert r.status_code == 403
        assert client.get(f"{API}/parent/children/{world['child_a'].id}/school", headers=_headers(world["pa"])).status_code == 200

    def test_rejects_unknown_transport(self, client, world):
        r = client.put(f"{API}/parent/children/{world['child_a'].id}/school", headers=_headers(world["pa"]),
                       json={"school_transport": "helicopter"})
        assert r.status_code == 422


# ── Absences ─────────────────────────────────────────────────────────────

class TestAbsences:
    def test_parent_reports_absence_and_staff_sees_it(self, client, db, world, monkeypatch):
        monkeypatch.setattr(settings, "DAYCARE_EMAIL", "office@example.com")
        today = date.today()
        r = client.post(f"{API}/parent/absences", headers=_headers(world["pa"]), json={
            "child_id": str(world["child_a"].id), "start_date": today.isoformat(), "reason": "sick", "note": "Fever",
        })
        assert r.status_code == 201, r.text
        assert r.json()["reported_by_role"] == "parent"
        assert db.query(EmailLog).filter(EmailLog.template_key == "absence_reported_center").count() == 1

        staff_list = client.get(f"{API}/absences/today", headers=_headers(world["staff"])).json()
        assert [a["child_name"] for a in staff_list] == ["KidAlpha Alpha"]
        summary = client.get(f"{API}/dashboard/summary", headers=_headers(world["staff"])).json()
        assert summary["absent_today"] == 1

        mine = client.get(f"{API}/parent/children", headers=_headers(world["pa"])).json()
        assert mine[0]["today_absent"]["reason"] == "sick"

    def test_parent_cannot_report_for_other_child_or_past(self, client, world):
        r = client.post(f"{API}/parent/absences", headers=_headers(world["pa"]), json={
            "child_id": str(world["child_b"].id), "start_date": date.today().isoformat(), "reason": "sick"})
        assert r.status_code == 403
        r = client.post(f"{API}/parent/absences", headers=_headers(world["pa"]), json={
            "child_id": str(world["child_a"].id), "start_date": (date.today() - timedelta(days=3)).isoformat(), "reason": "sick"})
        assert r.status_code == 422
        r = client.post(f"{API}/parent/absences", headers=_headers(world["pa"]), json={
            "child_id": str(world["child_a"].id), "start_date": date.today().isoformat(),
            "end_date": (date.today() - timedelta(days=1)).isoformat(), "reason": "sick"})
        assert r.status_code == 422

    def test_staff_records_absence_for_family_and_parent_sees_and_cancels(self, client, world):
        start = _next_weekday(2)
        r = client.post(f"{API}/absences/", headers=_headers(world["staff"]), json={
            "child_id": str(world["child_a"].id), "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=2)).isoformat(), "reason": "vacation"})
        assert r.status_code == 201, r.text
        aid = r.json()["id"]
        mine = client.get(f"{API}/parent/absences", headers=_headers(world["pa"])).json()
        assert [a["id"] for a in mine] == [aid] and mine[0]["reported_by_role"] == "staff"
        # Another family can't see or cancel it.
        assert client.get(f"{API}/parent/absences", headers=_headers(world["pb"])).json() == []
        assert client.delete(f"{API}/parent/absences/{aid}", headers=_headers(world["pb"])).status_code == 404
        assert client.delete(f"{API}/parent/absences/{aid}", headers=_headers(world["pa"])).status_code == 204
        assert client.get(f"{API}/parent/absences", headers=_headers(world["pa"])).json() == []

    def test_revoked_guardian_sees_nothing(self, client, world):
        client.post(f"{API}/absences/", headers=_headers(world["staff"]), json={
            "child_id": str(world["child_a"].id), "start_date": _next_weekday().isoformat(), "reason": "sick"})
        assert client.get(f"{API}/parent/absences", headers=_headers(world["prev"])).json() == []
        cal = client.get(f"{API}/parent/calendar", params={"year": date.today().year, "month": date.today().month},
                         headers=_headers(world["prev"])).json()
        assert cal["absences"] == [] and cal["children"] == []

    def test_absence_shows_on_staff_calendar_and_is_not_flagged(self, client, db, world):
        day = date.today() - timedelta(days=7)
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        # Every active child is absent that day: the day is not "attention".
        for child in (world["child_a"], world["child_b"]):
            db.add(ChildAbsence(child_id=child.id, start_date=day, end_date=day, reason="family",
                                reported_by=world["staff"].id, reported_by_role="staff"))
        db.commit()
        days = client.get(f"{API}/calendar/month", params={"year": day.year, "month": day.month},
                          headers=_headers(world["staff"])).json()["days"]
        cell = next(d for d in days if d["date"] == day.isoformat())
        assert cell["absence_count"] == 2 and cell["status"] == "normal"
        detail = client.get(f"{API}/calendar/day", params={"date": day.isoformat()}, headers=_headers(world["staff"])).json()
        assert detail["summary"]["total_absences"] == 2

    def test_cacfp_readiness_flags_meal_for_absent_child(self, client, db, world):
        day = date.today() - timedelta(days=40)
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        db.add(ChildAbsence(child_id=world["child_a"].id, start_date=day, end_date=day, reason="sick",
                            reported_by=world["pa"].id, reported_by_role="parent"))
        db.add(Activity(child_id=world["child_a"].id, activity_date=day, activity_time=datetime.combine(day, time(12)),
                        activity_type="meal", meal_type="lunch", activity_name="Lunch", logged_by=world["staff"].id))
        db.commit()
        r = client.get(f"{API}/cacfp/claims/readiness", params={"year": day.year, "month": day.month},
                       headers=_headers(world["admin"]))
        assert r.status_code == 200, r.text
        check = next(c for c in r.json()["checks"] if c["key"] == "absent_meals")
        assert check["status"] == "fail" and check["items"][0]["why"] == "reported absent"


# ── Center calendar events ───────────────────────────────────────────────

class TestCenterEvents:
    def test_only_admin_creates_events(self, client, world):
        body = {"title": "Field trip", "event_type": "field_trip", "start_date": _next_weekday().isoformat()}
        assert client.post(f"{API}/center-events/", headers=_headers(world["staff"]), json=body).status_code == 403
        assert client.post(f"{API}/center-events/", headers=_headers(world["admin"]), json=body).status_code == 201

    def test_closure_with_alert_and_email(self, client, db, world):
        day = _next_weekday(3)
        r = client.post(f"{API}/center-events/", headers=_headers(world["admin"]), json={
            "title": "Snow day", "event_type": "closure", "start_date": day.isoformat(),
            "notify_parents": True, "send_email": True})
        assert r.status_code == 201, r.text
        # Parents A and B are emailed; the revoked guardian is not.
        assert r.json()["emailed"] == 2
        to = {e.to_email for e in db.query(EmailLog).filter(EmailLog.template_key == "center_announcement").all()}
        assert to == {"parent.a@example.com", "parent.b@example.com"}

        cal = client.get(f"{API}/parent/calendar", params={"year": day.year, "month": day.month},
                         headers=_headers(world["pa"])).json()
        assert [e["title"] for e in cal["events"]] == ["Snow day"] and cal["events"][0]["closed"] is True
        days = client.get(f"{API}/calendar/month", params={"year": day.year, "month": day.month},
                          headers=_headers(world["staff"])).json()["days"]
        cell = next(d for d in days if d["date"] == day.isoformat())
        assert cell["closed"] is True and cell["status"] == "closed"

        alerts = client.get(f"{API}/parent/announcements", headers=_headers(world["pa"])).json()
        assert alerts[0]["category"] == "closure" and "closed" in alerts[0]["content"]

        # Removing the event removes its alert.
        assert client.delete(f"{API}/center-events/{r.json()['id']}", headers=_headers(world["admin"])).status_code == 204
        assert client.get(f"{API}/parent/announcements", headers=_headers(world["pa"])).json() == []

    def test_event_validation(self, client, world):
        h = _headers(world["admin"])
        d = _next_weekday().isoformat()
        assert client.post(f"{API}/center-events/", headers=h, json={"title": "x", "event_type": "party", "start_date": d}).status_code == 422
        assert client.post(f"{API}/center-events/", headers=h, json={"title": "Early", "event_type": "early_closure", "start_date": d}).status_code == 422
        ok = client.post(f"{API}/center-events/", headers=h, json={"title": "Early", "event_type": "early_closure", "start_date": d, "end_time": "13:00"})
        assert ok.status_code == 201
        upd = client.put(f"{API}/center-events/{ok.json()['id']}", headers=h, json={"title": "Close at 1"})
        assert upd.status_code == 200 and upd.json()["end_time"] == "13:00"


# ── Alerts ───────────────────────────────────────────────────────────────

class TestAnnouncements:
    def test_admin_posts_alert_parent_reads_it(self, client, db, world):
        assert client.post(f"{API}/announcements/", headers=_headers(world["staff"]),
                           json={"title": "Hi", "content": "Hello"}).status_code == 403
        r = client.post(f"{API}/announcements/", headers=_headers(world["admin"]), json={
            "title": "Picture day", "content": "Wear something bright", "category": "event"})
        assert r.status_code == 201, r.text
        aid = r.json()["id"]
        assert r.json()["email_count"] == 0  # in-app only unless asked

        h = _headers(world["pa"])
        assert client.get(f"{API}/parent/unread", headers=h).json()["announcements"] == 1
        assert client.get(f"{API}/parent/announcements", headers=h).json()[0]["read"] is False
        assert client.post(f"{API}/parent/announcements/{aid}/read", headers=h).status_code == 204
        assert client.post(f"{API}/parent/announcements/{aid}/read", headers=h).status_code == 204  # idempotent
        assert client.get(f"{API}/parent/unread", headers=h).json()["announcements"] == 0

        listing = client.get(f"{API}/announcements/", headers=_headers(world["admin"])).json()
        assert listing["recipient_count"] == 2
        assert listing["announcements"][0]["read_count"] == 1

        emailed = client.post(f"{API}/announcements/{aid}/email", headers=_headers(world["admin"]))
        assert emailed.status_code == 200 and emailed.json()["email_count"] == 2
        assert client.post(f"{API}/announcements/{aid}/email", headers=_headers(world["admin"])).status_code == 409

    def test_expired_and_future_alerts_are_hidden(self, client, db, world):
        db.add(Announcement(title="Old", content="x", announcement_date=date.today() - timedelta(days=10),
                            expires_on=date.today() - timedelta(days=1), created_by=world["admin"].id))
        db.add(Announcement(title="Later", content="x", announcement_date=date.today() + timedelta(days=5),
                            created_by=world["admin"].id))
        db.commit()
        assert client.get(f"{API}/parent/announcements", headers=_headers(world["pa"])).json() == []

    def test_revoked_only_guardian_gets_no_alerts(self, client, world):
        client.post(f"{API}/announcements/", headers=_headers(world["admin"]), json={"title": "A", "content": "B"})
        assert client.get(f"{API}/parent/announcements", headers=_headers(world["prev"])).status_code == 404
        assert client.get(f"{API}/parent/unread", headers=_headers(world["prev"])).json() == {"announcements": 0, "messages": 0}


# ── Messaging ────────────────────────────────────────────────────────────

class TestMessaging:
    def _start(self, client, world, **extra):
        body = {"subject": "Pickup Friday", "body": "Grandma will pick up at 4.", **extra}
        r = client.post(f"{API}/parent/messages/threads", headers=_headers(world["pa"]), json=body)
        assert r.status_code == 201, r.text
        return r.json()

    def test_parent_to_center_and_reply(self, client, db, world, monkeypatch):
        monkeypatch.setattr(settings, "DAYCARE_EMAIL", "office@example.com")
        t = self._start(client, world, child_id=str(world["child_a"].id))
        assert db.query(EmailLog).filter(EmailLog.template_key == "new_message_center").count() == 1

        sh = _headers(world["staff"])
        assert client.get(f"{API}/messages/unread-count", headers=sh).json()["unread"] == 1
        inbox = client.get(f"{API}/messages/threads", headers=sh).json()
        assert inbox[0]["parent_name"] == "Pat Alpha" and inbox[0]["child_name"] == "KidAlpha Alpha"
        detail = client.get(f"{API}/messages/threads/{t['id']}", headers=sh).json()
        assert detail["messages"][0]["body"] == "Grandma will pick up at 4."
        assert client.get(f"{API}/messages/unread-count", headers=sh).json()["unread"] == 0

        r = client.post(f"{API}/messages/threads/{t['id']}/messages", headers=sh, json={"body": "Thanks, noted!"})
        assert r.status_code == 201
        # The parent is told a message is waiting, never what it says.
        log = db.query(EmailLog).filter(EmailLog.template_key == "new_message_parent").one()
        assert log.to_email == "parent.a@example.com"

        ph = _headers(world["pa"])
        assert client.get(f"{API}/parent/unread", headers=ph).json()["messages"] == 1
        mine = client.get(f"{API}/parent/messages/threads/{t['id']}", headers=ph).json()
        reply = mine["messages"][1]
        # Staff appear as first name + role only (#30).
        assert reply["sender"] == {"name": "Mia", "role": "Caregiver"} and reply["from_me"] is False
        assert mine["messages"][0]["read_at"] is not None  # read receipt for the parent's message
        assert client.get(f"{API}/parent/unread", headers=ph).json()["messages"] == 0

        client.post(f"{API}/parent/messages/threads/{t['id']}/messages", headers=ph, json={"body": "Great"})
        assert client.get(f"{API}/messages/unread-count", headers=sh).json()["unread"] == 1

    def test_other_family_cannot_read_thread(self, client, world):
        t = self._start(client, world)
        hb = _headers(world["pb"])
        assert client.get(f"{API}/parent/messages/threads", headers=hb).json() == []
        assert client.get(f"{API}/parent/messages/threads/{t['id']}", headers=hb).status_code == 404
        assert client.post(f"{API}/parent/messages/threads/{t['id']}/messages", headers=hb, json={"body": "x"}).status_code == 404

    def test_parent_cannot_open_thread_about_other_child(self, client, world):
        r = client.post(f"{API}/parent/messages/threads", headers=_headers(world["pa"]),
                        json={"subject": "x", "body": "y", "child_id": str(world["child_b"].id)})
        assert r.status_code == 403

    def test_thread_hidden_after_access_revoked(self, client, db, world):
        t = self._start(client, world, child_id=str(world["child_a"].id))
        link = db.query(ChildParent).filter(ChildParent.parent_id == world["parent_a"].id).first()
        link.access_level = "revoked"
        db.commit()
        # Revoking also signs the guardian out; a fresh token still sees nothing.
        h = _headers(world["pa"])
        assert client.get(f"{API}/parent/messages/threads", headers=h).json() == []
        assert client.get(f"{API}/parent/messages/threads/{t['id']}", headers=h).status_code == 404
        r = client.post(f"{API}/messages/threads/{t['id']}/messages", headers=_headers(world["staff"]), json={"body": "hi"})
        assert r.status_code == 409

    def test_staff_starts_thread(self, client, db, world):
        sh = _headers(world["staff"])
        r = client.post(f"{API}/messages/threads", headers=sh, json={
            "parent_id": str(world["parent_b"].id), "subject": "Forms", "body": "Please bring the medical form."})
        assert r.status_code == 201, r.text
        assert client.get(f"{API}/parent/unread", headers=_headers(world["pb"])).json()["messages"] == 1
        # A guardian with only revoked access can't be messaged.
        r = client.post(f"{API}/messages/threads", headers=sh, json={
            "parent_id": str(world["parent_r"].id), "subject": "x", "body": "y"})
        assert r.status_code == 409
        # Nor one who never activated the portal.
        _, no_login = _family(db, "Charlie", None, email="c@example.com")
        r = client.post(f"{API}/messages/threads", headers=sh, json={"parent_id": str(no_login.id), "subject": "x", "body": "y"})
        assert r.status_code == 409

    def test_inbox_search_and_close(self, client, world):
        t = self._start(client, world)
        sh = _headers(world["staff"])
        assert len(client.get(f"{API}/messages/threads", params={"q": "grandma"}, headers=sh).json()) == 1
        assert client.get(f"{API}/messages/threads", params={"q": "nothing-like-this"}, headers=sh).json() == []
        assert client.patch(f"{API}/messages/threads/{t['id']}", headers=sh, json={"status": "closed"}).json()["status"] == "closed"
        assert client.get(f"{API}/messages/threads", params={"status": "open"}, headers=sh).json() == []
