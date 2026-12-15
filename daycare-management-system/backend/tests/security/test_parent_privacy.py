# Parent portal privacy tests (#27 feed delay, #29 redaction, #30 caregivers)
# ============================================

from datetime import date, datetime, time, timedelta

import pytest

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.child import Child, ChildParent, Parent
from app.models.daily_operations import Activity
from app.models.health_safety import IncidentReport
from app.models.user import User
from app.services.parent_privacy import PLACEHOLDER, Redactor

API = f"{settings.API_V1_PREFIX}/parent"


def _user(db, email, role, first, last):
    u = User(email=email, password_hash=get_password_hash("pw123456"), first_name=first, last_name=last,
             role=role, is_active=True)
    db.add(u)
    db.commit()
    return u


def _child(db, first, last):
    c = Child(first_name=first, last_name=last, date_of_birth=date(2021, 1, 1), enrollment_date=date(2024, 1, 1),
              is_active=True)
    db.add(c)
    db.commit()
    return c


@pytest.fixture
def world(db):
    parent_user = _user(db, "mom@example.com", "parent", "Pat", "Lopez")
    staff = _user(db, "teacher@example.com", "staff", "Jordan", "Smithers")
    ava = _child(db, "Ava", "Lopez")
    leo = _child(db, "Leo", "Lopez")          # sibling, same family
    mia = _child(db, "Mia", "Chen")           # another family
    noah = _child(db, "Noah", "Williams")     # another family
    p = Parent(first_name="Pat", last_name="Lopez", phone_primary="555-0100", user_id=parent_user.id)
    db.add(p)
    db.flush()
    for c in (ava, leo):
        db.add(ChildParent(child_id=c.id, parent_id=p.id, relationship_type="mother"))
    db.commit()
    headers = {"Authorization": f"Bearer {create_access_token({'sub': parent_user.email})}"}
    return dict(headers=headers, staff=staff, ava=ava, leo=leo, mia=mia, noah=noah)


def _activity(db, child, staff, name, desc, created):
    a = Activity(child_id=child.id, activity_date=created.date(), activity_time=created, activity_type="play",
                 activity_name=name, description=desc, logged_by=staff.id)
    db.add(a)
    db.flush()
    a.created_at = created
    db.commit()
    return a


def test_feed_delay_hides_fresh_entries(client, db, world):
    now = datetime.utcnow()
    _activity(db, world["ava"], world["staff"], "Blocks", "Built a tower", now - timedelta(minutes=10))
    _activity(db, world["ava"], world["staff"], "Painting", "Just logged", now - timedelta(minutes=1))
    r = client.get(f"{API}/children/{world['ava'].id}/activities", headers=world["headers"])
    assert r.status_code == 200, r.text
    names = [a["activity_name"] for a in r.json()]
    assert names == ["Blocks"]


def test_feed_redacts_other_children_and_shows_first_name_only(client, db, world):
    _activity(db, world["ava"], world["staff"], "Play with Mia",
              "Ava and Mia Chen shared blocks; Noah's tower fell. Leo joined too.",
              datetime.utcnow() - timedelta(hours=1))
    item = client.get(f"{API}/children/{world['ava'].id}/activities", headers=world["headers"]).json()[0]
    assert item["activity_name"] == f"Play with {PLACEHOLDER}"
    assert "Mia" not in item["description"] and "Noah" not in item["description"] and "Chen" not in item["description"]
    assert f"{PLACEHOLDER}'s tower" in item["description"]
    assert "Ava" in item["description"] and "Leo" in item["description"]  # own children stay
    assert item["logged_by"] == {"first_name": "Jordan", "role_title": "Caregiver"}
    assert "Smithers" not in str(item) and item["photo_url"] is None


def test_incidents_need_parent_notification_and_are_redacted(client, db, world):
    common = dict(child_id=world["ava"].id, incident_time=time(10), incident_type="injury",
                  circumstances="Playground", action_taken="Ice pack", reported_by=world["staff"].id)
    db.add(IncidentReport(incident_date=date.today(), description="Draft, not reviewed", parent_notified=False, **common))
    db.add(IncidentReport(incident_date=date.today(), description="Noah Williams pushed Ava", parent_notified=True,
                          witnesses="Mia Chen", **common))
    db.commit()
    r = client.get(f"{API}/children/{world['ava'].id}/incidents", headers=world["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body) == 1
    inc = body[0]
    assert inc["description"] == f"{PLACEHOLDER} pushed Ava"
    assert inc["other_children_mentioned"] is True
    assert "witnesses" not in inc and "Smithers" not in str(inc)


def test_reports_are_redacted(client, db, world):
    from app.models.communication import DailyReport
    db.add(DailyReport(child_id=world["ava"].id, report_date=date.today(),
                       ai_generated_summary="Ava played with Mia all morning.", custom_notes="Noah shared a snack."))
    db.commit()
    rep = client.get(f"{API}/children/{world['ava'].id}/reports", headers=world["headers"]).json()[0]
    assert rep["ai_generated_summary"] == f"Ava played with {PLACEHOLDER} all morning."
    assert rep["custom_notes"] == f"{PLACEHOLDER} shared a snack."


def test_caregivers_first_name_and_role_only(client, world):
    r = client.get(f"{API}/caregivers", headers=world["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert {"first_name": "Jordan", "role_title": "Caregiver"} in body["caregivers"]
    assert "licensing" in body["statement"]
    assert "Smithers" not in str(body) and "teacher@example.com" not in str(body)


def test_other_familys_child_is_forbidden(client, world):
    for path in ("activities", "incidents"):
        assert client.get(f"{API}/children/{world['mia'].id}/{path}", headers=world["headers"]).status_code == 403


def test_redactor_full_name_collapses(db, world):
    r = Redactor(db, [world["ava"], world["leo"]])
    text, n = r.redact("Mia Chen and mia chen")
    assert text == f"{PLACEHOLDER} and {PLACEHOLDER}" and n == 2
    assert r.redact(None) == (None, 0)
