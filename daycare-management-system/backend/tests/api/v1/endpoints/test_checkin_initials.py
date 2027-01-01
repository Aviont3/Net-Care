"""Optional check-in initials stay off until the director turns them on."""

from datetime import date

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.child import Child
from app.models.pickup_record import AttendanceAcknowledgment
from app.models.user import User

API = settings.API_V1_PREFIX


def _h(user):
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


def test_checkin_initials_are_off_until_the_director_turns_them_on(client, db):
    staff = User(email="in-staff@example.com", password_hash=get_password_hash("Desk-password-1"), first_name="Dee", last_name="Desk", role="staff", is_active=True)
    admin = User(email="in-admin@example.com", password_hash=get_password_hash("Desk-password-1"), first_name="Ada", last_name="Admin", role="admin", is_active=True)
    child = Child(first_name="Lila", last_name="Ray", date_of_birth=date(2022, 1, 1), enrollment_date=date(2024, 1, 1), is_active=True)
    db.add_all([staff, admin, child])
    db.commit()

    plain = client.post(f"{API}/attendance/check-in", headers=_h(staff), json={
        "child_id": str(child.id), "check_in_time": "08:00:00", "check_in_by_name": "Ana Ray",
    })
    assert plain.status_code == 201, plain.text
    assert db.query(AttendanceAcknowledgment).count() == 0

    assert client.patch(f"{API}/attendance/initials-settings", headers=_h(staff), json={"require_checkin_initials": True}).status_code == 403
    turned = client.patch(f"{API}/attendance/initials-settings", headers=_h(admin), json={"require_checkin_initials": True})
    assert turned.status_code == 200
    assert turned.json()["require_checkin_initials"] is True
