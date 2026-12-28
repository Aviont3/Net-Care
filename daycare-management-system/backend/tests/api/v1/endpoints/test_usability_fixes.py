"""Endpoints the child profile, attendance page and parent list depend on."""
import os
import time
from datetime import date, time as clock, timedelta
from uuid import uuid4

from app.core.config import settings
from app.models.child import Child
from app.models.compliance_monitoring import ComplianceAlert
from app.models.daily_operations import Attendance

API = settings.API_V1_PREFIX


def test_parents_of_child(client, auth_headers, test_child_with_parent, test_parent):
    r = client.get(f"{API}/parents/child/{test_child_with_parent.id}", headers=auth_headers)
    assert r.status_code == 200
    assert [p["id"] for p in r.json()] == [str(test_parent.id)]
    assert r.json()[0]["phone_primary"] == test_parent.phone_primary


def test_attendance_date_range(client, db, auth_headers, test_child, test_user):
    today = date.today()
    for back in (0, 3, 10):
        db.add(Attendance(child_id=test_child.id, attendance_date=today - timedelta(days=back),
                          check_in_time=clock(8, 0), check_in_by_name="Pat", recorded_by=test_user.id))
    db.commit()
    r = client.get(f"{API}/attendance/", headers=auth_headers, params={
        "start_date": str(today - timedelta(days=5)), "end_date": str(today), "page_size": 2000})
    assert r.status_code == 200
    assert {a["attendance_date"] for a in r.json()} == {str(today), str(today - timedelta(days=3))}


def test_search_by_full_name(client, auth_headers, test_child, test_parent):
    kids = client.get(f"{API}/children/", headers=auth_headers,
                      params={"search": f"{test_child.first_name} {test_child.last_name}"}).json()
    assert kids["total"] == 1
    parents = client.get(f"{API}/parents/", headers=auth_headers,
                         params={"search": f"{test_parent.first_name} {test_parent.last_name}"}).json()
    assert len(parents) == 1


def test_parent_saved_with_blank_email(client, auth_headers, test_parent):
    r = client.post(f"{API}/parents/", headers=auth_headers,
                    json={"first_name": "No", "last_name": "Email", "email": "", "phone_primary": "555-0100"})
    assert r.status_code == 201 and r.json()["email"] is None
    r = client.put(f"{API}/parents/{test_parent.id}", headers=auth_headers, json={"email": "  "})
    assert r.status_code == 200 and r.json()["email"] is None


def test_server_day_is_the_centers_day():
    assert os.environ["TZ"] == settings.CENTER_TIMEZONE
    assert time.tzname[0] == "CST"  # default America/Chicago, whatever the host uses


_TWO_EMERGENCY_CONTACTS = [
    {"name": "Ann Lee", "relationship_type": "aunt", "phone_primary": "555-0102", "priority_order": 1},
    {"name": "Ben Lee", "relationship_type": "uncle", "phone_primary": "555-0103", "priority_order": 2},
]


def _enroll_payload(**guardian_extra):
    guardian = {"first_name": "Jo", "last_name": "Lee", "email": "", "phone_primary": "555-0101"}
    guardian.update(guardian_extra)
    return {
        "guardians": [guardian],
        "children": [{"first_name": "Bo", "last_name": "Lee", "date_of_birth": "2023-01-01", "enrollment_date": "2026-12-01",
                      "guardian_relationships": [{"guardian_index": 0, "relationship_type": "mother"}]}],
        "emergency_contacts": list(_TWO_EMERGENCY_CONTACTS),
    }


def test_enroll_family_with_blank_email(client, auth_headers):
    r = client.post(f"{API}/enrollment/family", headers=auth_headers, json=_enroll_payload(email=""))
    assert r.status_code == 201, r.text
    assert r.json()["guardians"][0]["email"] is None
    assert "invite_code" not in r.text


def test_enroll_family_rejects_invalid_email(client, auth_headers):
    r = client.post(f"{API}/enrollment/family", headers=auth_headers, json=_enroll_payload(email="not-an-email"))
    assert r.status_code == 422, r.text
    r = client.post(f"{API}/enrollment/family", headers=auth_headers, json=_enroll_payload(email=None))
    assert r.status_code == 201, r.text
    assert r.json()["guardians"][0]["email"] is None


def test_enroll_family_requires_two_emergency_contacts(client, auth_headers):
    payload = _enroll_payload(email="jo.lee@example.com")
    payload["emergency_contacts"] = payload["emergency_contacts"][:1]
    r = client.post(f"{API}/enrollment/family", headers=auth_headers, json=payload)
    assert r.status_code == 400, r.text
    assert "2 emergency contacts" in r.json()["detail"]


def test_children_counts_cover_every_page(client, db, auth_headers, test_child, test_user):
    for n in range(3):
        db.add(Child(first_name=f"Kid{n}", last_name="Z", date_of_birth=date(2023, 1, 1), enrollment_date=date(2026, 1, 1),
                     is_active=n > 0, allergies="Peanuts" if n else "", created_by=test_user.id))
    db.commit()
    body = client.get(f"{API}/children/", headers=auth_headers, params={"page_size": 1}).json()
    assert len(body["children"]) == 1
    assert (body["total"], body["active"]) == (4, 3)
    assert body["with_allergies"] == 2 + bool(test_child.allergies)


def test_dashboard_counts_what_needs_attention(client, db, auth_headers, admin_headers):
    db.add(ComplianceAlert(alert_type="expiring_credential", entity_type="staff", entity_id=uuid4(),
                           description="CPR expires", severity="high"))
    db.commit()
    assert client.get(f"{API}/dashboard/summary", headers=admin_headers).json()["compliance_alerts"] == 1
    # Staff can't open the compliance page, so they aren't counted alerts from it.
    staff = client.get(f"{API}/dashboard/summary", headers=auth_headers).json()
    assert (staff["compliance_alerts"], staff["incidents_to_notify"]) == (0, 0)
