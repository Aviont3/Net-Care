"""Daily sign-in/sign-out sheet."""

from datetime import date, time

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.child import Child, ChildParent, Parent
from app.models.daily_operations import Attendance
from app.models.user import User

API = settings.API_V1_PREFIX


def _h(user):
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


def test_daily_sheet_marks_old_checkouts_as_not_collected_and_csv_is_director_only(client, db):
    staff = User(email="sheet-staff@example.com", password_hash=get_password_hash("Desk-password-1"), first_name="Dee", last_name="Desk", role="staff", is_active=True)
    admin = User(email="sheet-admin@example.com", password_hash=get_password_hash("Desk-password-1"), first_name="Ada", last_name="Admin", role="admin", is_active=True)
    db.add_all([staff, admin])
    db.flush()
    parent = Parent(first_name="Ana", last_name="Ray", email="sheet-parent@example.com", phone_primary="555")
    child = Child(first_name="Lila", last_name="Ray", date_of_birth=date(2022, 1, 1), enrollment_date=date(2024, 1, 1), is_active=True)
    db.add_all([parent, child])
    db.flush()
    db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type="mother"))
    stay = Attendance(
        child_id=child.id, attendance_date=date.today(), check_in_time=time(8), check_out_time=time(17),
        check_in_by_name="Ana Ray", check_out_by_name="Ana Ray", recorded_by=staff.id,
    )
    db.add(stay)
    db.commit()

    sheet = client.get(f"{API}/attendance/daily-sheet", headers=_h(staff))
    assert sheet.status_code == 200, sheet.text
    assert sheet.json()["rows"][0]["initials"] == "Not collected"
    assert sheet.json()["confidential"] is True
    assert client.get(f"{API}/attendance/daily-sheet", headers=_h(staff), params={"export": "csv"}).status_code == 403
    csv = client.get(f"{API}/attendance/daily-sheet", headers=_h(admin), params={"export": "csv"})
    assert csv.status_code == 200
    assert "Not collected" in csv.text
    assert "drawn" not in csv.text or "strokes" not in csv.text
