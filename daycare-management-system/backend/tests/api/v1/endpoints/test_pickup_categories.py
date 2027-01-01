"""Regular and occasional pickups, door-request relationship, and parent disputes."""

from datetime import date, time

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.audit import AuditLog
from app.models.child import Child, ChildParent, Parent
from app.models.daily_operations import Attendance
from app.models.pickup import PickupPass
from app.models.user import User

API = settings.API_V1_PREFIX
DRAWN = {"strokes": [[[0.1, 0.5], [0.2, 0.3], [0.3, 0.6], [0.4, 0.4], [0.6, 0.5]]]}


def _h(user):
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


def test_parent_can_mark_a_regular_pickup_and_dispute_a_release(client, db):
    staff = User(email="cat-staff@example.com", password_hash=get_password_hash("Desk-password-1"), first_name="Dee", last_name="Desk", role="staff", is_active=True)
    parent_user = User(email="cat-parent@example.com", password_hash=get_password_hash("Desk-password-1"), first_name="Ana", last_name="Ray", role="parent", is_active=True)
    db.add_all([staff, parent_user])
    db.flush()
    parent = Parent(first_name="Ana", last_name="Ray", email=parent_user.email, phone_primary="555", user_id=parent_user.id)
    child = Child(first_name="Lila", last_name="Ray", date_of_birth=date(2022, 1, 1), enrollment_date=date(2024, 1, 1), is_active=True)
    db.add_all([parent, child])
    db.flush()
    db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type="mother", has_custody=True, can_pickup=True))
    stay = Attendance(child_id=child.id, attendance_date=date.today(), check_in_time=time(8), check_in_by_name="Ana Ray", recorded_by=staff.id)
    db.add(stay)
    db.commit()

    created = client.post(f"{API}/parent/pickup-passes", headers=_h(parent_user), json={
        "child_ids": [str(child.id)], "person_name": "Rosa Diaz", "person_relationship": "Aunt",
        "pickup_frequency": "regular", "start_date": str(date.today()), "end_date": str(date.today()),
        "signature": DRAWN,
    })
    assert created.status_code == 201, created.text
    assert created.json()["pickup_frequency"] == "regular"
    assert db.query(PickupPass).one().pickup_frequency == "regular"

    asked = client.post(f"{API}/pickup-passes/requests", headers=_h(staff), json={
        "child_id": str(child.id), "person_name": "Omar Reed", "person_relationship": "Uncle",
    })
    assert asked.status_code == 201, asked.text
    assert asked.json()["person_relationship"] == "Uncle"

    out = client.patch(f"{API}/attendance/{stay.id}/check-out", headers=_h(staff), json={
        "check_out_time": "17:00", "check_out_by_name": "Ana Ray",
    })
    assert out.status_code == 200, out.text
    portal = client.get(f"{API}/parent/children/{child.id}/attendance", headers=_h(parent_user))
    assert portal.json()[0]["picked_up_by"] == "Ana Ray"
    dispute = client.post(f"{API}/parent/children/{child.id}/attendance/{stay.id}/dispute", headers=_h(parent_user))
    assert dispute.status_code == 200
    assert db.query(AuditLog).filter(AuditLog.action == "pickup_disputed").count() == 1
    db.refresh(stay)
    assert stay.check_out_time is not None
