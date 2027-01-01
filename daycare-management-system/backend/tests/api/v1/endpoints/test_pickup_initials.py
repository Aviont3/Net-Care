"""Pickup initials at check-out. Authorization still decides who may take the child."""

from datetime import date, time

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.child import Child, ChildParent, Parent
from app.models.daily_operations import Attendance
from app.models.pickup_record import AttendanceAcknowledgment
from app.models.user import User

API = settings.API_V1_PREFIX
PASSWORD = "Desk-password-1"
DRAWN = [[[0.1, 0.2], [0.2, 0.7], [0.35, 0.3], [0.5, 0.75]]]


def _h(user):
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


def _user(db, email, role):
    user = User(
        email=email, password_hash=get_password_hash(PASSWORD), first_name=role.title(),
        last_name="User", role=role, is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def _world(db):
    staff = _user(db, "initials-staff@example.com", "staff")
    admin = _user(db, "initials-admin@example.com", "admin")
    parent_user = _user(db, "initials-parent@example.com", "parent")
    parent = Parent(first_name="Ana", last_name="Ray", email=parent_user.email, phone_primary="555", user_id=parent_user.id)
    child = Child(first_name="Lila", last_name="Ray", date_of_birth=date(2022, 1, 1), enrollment_date=date(2024, 1, 1), is_active=True)
    db.add_all([parent, child])
    db.flush()
    db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type="mother", is_primary=True))
    stay = Attendance(
        child_id=child.id, attendance_date=date.today(), check_in_time=time(8),
        check_in_by_name="Ana Ray", recorded_by=staff.id,
    )
    db.add(stay)
    db.commit()
    return staff, admin, parent, child, stay


def _checkout(client, user, stay, **extra):
    body = {"check_out_time": "17:00", "check_out_by_name": "Ana Ray", **extra}
    return client.patch(f"{API}/attendance/{stay.id}/check-out", headers=_h(user), json=body)


def test_old_client_can_still_check_out_without_initials(client, db):
    staff, _admin, _parent, _child, stay = _world(db)
    response = _checkout(client, staff, stay)
    assert response.status_code == 200
    assert response.json()["has_pickup_initials"] is False
    assert db.query(AttendanceAcknowledgment).count() == 0


def test_typed_and_drawn_initials_are_stored_without_changing_authorization(client, db):
    staff, _admin, parent, _child, stay = _world(db)
    response = _checkout(
        client, staff, stay, guardian_id=str(parent.id), initials_method="typed",
        initials_text="AR", source="staff_attendance",
    )
    assert response.status_code == 200, response.text
    assert response.json()["check_out_by_name"] == "Ana Ray"
    assert response.json()["has_pickup_initials"] is True
    detail = client.get(f"{API}/attendance/{stay.id}/acknowledgment", headers=_h(staff))
    assert detail.status_code == 200
    assert detail.json()["typed_initials"] == "AR"
    assert detail.json()["person_relationship"] == "mother"
    assert "strokes" in detail.json()


def test_drawn_initials_accept_a_narrow_mark(client, db):
    staff, _admin, parent, _child, stay = _world(db)
    response = _checkout(
        client, staff, stay, guardian_id=str(parent.id), initials_method="drawn", initials_strokes=DRAWN,
    )
    assert response.status_code == 200, response.text
    assert client.get(f"{API}/attendance/{stay.id}/acknowledgment", headers=_h(staff)).json()["method"] == "drawn"


def test_blank_initials_and_both_initials_and_override_are_rejected(client, db):
    staff, admin, parent, _child, stay = _world(db)
    assert _checkout(client, staff, stay, guardian_id=str(parent.id), initials_method="typed", initials_text=" ").status_code == 422
    both = _checkout(
        client, admin, stay, guardian_id=str(parent.id), initials_method="typed", initials_text="AR",
        initials_override_reason="unable", initials_override_password=PASSWORD,
    )
    assert both.status_code == 422
    db.refresh(stay)
    assert stay.check_out_time is None


def test_initials_do_not_let_an_unauthorized_person_take_the_child(client, db):
    staff, _admin, _parent, _child, stay = _world(db)
    response = _checkout(
        client, staff, stay, check_out_by_name="Unknown Person", initials_method="typed", initials_text="UP",
    )
    assert response.status_code == 403
    db.refresh(stay)
    assert stay.check_out_time is None


def test_only_the_director_can_override_missing_initials(client, db, monkeypatch):
    staff, admin, parent, _child, stay = _world(db)
    denied = _checkout(
        client, staff, stay, guardian_id=str(parent.id),
        initials_override_reason="unable", initials_override_password=PASSWORD,
    )
    assert denied.status_code == 403
    allowed = _checkout(
        client, admin, stay, guardian_id=str(parent.id),
        initials_override_reason="unable", initials_override_password=PASSWORD,
    )
    assert allowed.status_code == 200, allowed.text
    row = db.query(AttendanceAcknowledgment).one()
    assert row.method == "override"
    assert row.typed_initials is None
    assert row.staff_name == "Admin User"


def test_required_switch_rejects_a_checkout_with_no_initials(client, db, monkeypatch):
    staff, _admin, _parent, _child, stay = _world(db)
    monkeypatch.setattr(settings, "REQUIRE_PICKUP_INITIALS", True)
    response = _checkout(client, staff, stay)
    assert response.status_code == 422
    assert "Reload" in response.json()["detail"]


def test_repeat_checkout_and_delete_are_blocked_after_initials(client, db):
    staff, admin, parent, child, stay = _world(db)
    assert _checkout(client, staff, stay, guardian_id=str(parent.id), initials_method="typed", initials_text="AR").status_code == 200
    again = _checkout(client, staff, stay, guardian_id=str(parent.id), initials_method="typed", initials_text="AR")
    assert again.status_code == 400
    deleted = client.delete(f"{API}/attendance/{stay.id}", headers=_h(admin))
    assert deleted.status_code == 409
    gone = client.delete(f"{API}/children/{child.id}", headers=_h(admin))
    assert gone.status_code == 409


def test_parent_cannot_read_initials(client, db):
    staff, _admin, parent, _child, stay = _world(db)
    assert _checkout(client, staff, stay, guardian_id=str(parent.id), initials_method="typed", initials_text="AR").status_code == 200
    parent_user = db.query(User).filter(User.email == "initials-parent@example.com").one()
    response = client.get(f"{API}/attendance/{stay.id}/acknowledgment", headers=_h(parent_user))
    assert response.status_code in (401, 403)
