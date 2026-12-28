# Pickup by someone other than a parent
# ============================================

from datetime import date, time, timedelta

import pytest

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.audit import AuditLog
from app.models.child import Child, ChildParent, Parent
from app.models.daily_operations import Attendance
from app.models.enrollment_crm import EmailLog
from app.models.user import User

API = settings.API_V1_PREFIX
MINE = f"{API}/parent/pickup-passes"
DESK = f"{API}/pickup-passes"
DRAWN = {"strokes": [[[0.1, 0.5], [0.2, 0.3], [0.3, 0.6], [0.4, 0.4], [0.6, 0.5]]]}
STAFF_PASSWORD = "Desk-password-1"


def _h(user):
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


def _user(db, email, first, last, role):
    u = User(email=email, password_hash=get_password_hash(STAFF_PASSWORD), first_name=first, last_name=last, role=role, is_active=True)
    db.add(u)
    db.flush()
    return u


@pytest.fixture
def w(db):
    """Mom signs; dad is revoked; gran has an account but no custody; Zoe belongs to another family."""
    staff = _user(db, "desk@example.com", "Dee", "Desk", "staff")
    people = {}
    for key, first, last in (("mom", "Ana", "Ray"), ("dad", "Sam", "Ray"), ("gran", "Glo", "Ray"), ("other", "Oli", "Fox")):
        user = _user(db, f"{key}@example.com", first, last, "parent")
        parent = Parent(first_name=first, last_name=last, email=user.email, phone_primary="555", user_id=user.id)
        db.add(parent)
        people[key] = (user, parent)
    kids = [Child(first_name=n, last_name="Ray", date_of_birth=date(2022, 1, 1), enrollment_date=date(2024, 1, 1), is_active=True)
            for n in ("Lila", "Max", "Zoe")]
    db.add_all(kids)
    db.flush()
    for kid in kids[:2]:
        db.add(ChildParent(child_id=kid.id, parent_id=people["mom"][1].id, relationship_type="mother", is_primary=True))
        db.add(ChildParent(child_id=kid.id, parent_id=people["dad"][1].id, relationship_type="father", access_level="revoked"))
        db.add(ChildParent(child_id=kid.id, parent_id=people["gran"][1].id, relationship_type="grandparent", has_custody=False))
    db.add(ChildParent(child_id=kids[2].id, parent_id=people["other"][1].id, relationship_type="father"))
    stays = [Attendance(child_id=k.id, attendance_date=date.today(), check_in_time=time(8, 0), check_in_by_name="Ana Ray",
                        recorded_by=staff.id) for k in kids]
    db.add_all(stays)
    db.commit()
    return {"staff": staff, **{k: v[0] for k, v in people.items()}, "lila": kids[0], "max": kids[1], "zoe": kids[2],
            "stay": stays[0], "mom_link": db.query(ChildParent).filter_by(child_id=kids[0].id, parent_id=people["mom"][1].id).one()}


def _body(*kids, name="Rosa Diaz", start=None, end=None, signature=DRAWN):
    today = date.today()
    return {"child_ids": [str(k.id) for k in kids], "person_name": name, "person_relationship": "Aunt", "person_phone": "555-0199",
            "start_date": str(start or today), "end_date": str(end or start or today), "signature": signature}


def _signed(client, w, *kids, **kw):
    r = client.post(MINE, headers=_h(w["mom"]), json=_body(*(kids or (w["lila"],)), **kw))
    assert r.status_code == 201, r.text
    return r.json()


def _checkout(client, w, **extra):
    return client.patch(f"{API}/attendance/{w['stay'].id}/check-out", headers=_h(w["staff"]),
                        json={"check_out_time": "17:00", "check_out_by_name": "Rosa Diaz", **extra})


def test_signed_ahead_then_released_with_the_code(client, db, w):
    mine = _signed(client, w, w["lila"], w["max"])
    assert len(mine["pickup_code"]) == 6 and len(mine["children"]) == 2

    found = client.post(f"{DESK}/lookup", headers=_h(w["staff"]), json={"code": mine["pickup_code"]}).json()
    assert {f["child_name"] for f in found} == {"Lila Ray", "Max Ray"}
    lila = next(f for f in found if f["child_name"] == "Lila Ray")
    assert lila["signed_by"] == "Ana Ray" and lila["signature_strokes"] and lila["attendance_id"] == str(w["stay"].id)

    # Nobody leaves until staff have checked ID and noted how they are leaving.
    assert _checkout(client, w, pickup_pass_id=lila["id"]).status_code == 422
    r = _checkout(client, w, pickup_pass_id=lila["id"], check_out_by_name="Someone Else", pickup_id_check="photo_id", pickup_left_by="car")
    assert r.status_code == 200, r.text
    assert r.json()["check_out_by_name"] == "Rosa Diaz"  # the signed name, not what the client sent
    record = client.get(f"{DESK}/child/{w['lila'].id}", headers=_h(w["staff"])).json()
    assert record["releases"][0]["id_check"] == "photo_id" and record["releases"][0]["left_by"] == "car"
    assert {"pickup_signed"} == {a.action for a in db.query(AuditLog).all()}


def test_no_signature_no_release(client, w):
    r = _checkout(client, w, pickup_id_check="photo_id", pickup_left_by="car")
    assert r.status_code == 403 and "not signed" in r.json()["detail"]
    assert _checkout(client, w, check_out_by_name="Kiosk User").status_code == 403
    assert _checkout(client, w, check_out_by_name="ana  ray").status_code == 200


def test_setting_can_turn_the_rule_off(client, w, monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_PICKUP_SIGNATURE", False)
    assert _checkout(client, w, check_out_by_name="Sam Ray").status_code == 403  # custody still applies
    assert _checkout(client, w).status_code == 200


def test_ask_the_parent_at_the_door(client, db, w):
    ask = lambda: client.post(f"{DESK}/requests", headers=_h(w["staff"]), json={"child_id": str(w["lila"].id), "person_name": "Rosa Diaz"})  # noqa: E731
    first = ask()
    assert first.status_code == 201 and first.json()["status"] == "requested"
    assert first.json()["parents_asked"] == ["Ana Ray"]  # not the revoked guardian, not one without custody
    assert ask().json()["id"] == first.json()["id"]
    assert [e.to_email for e in db.query(EmailLog).all()] == ["mom@example.com"]
    checks = {"pickup_pass_id": first.json()["id"], "pickup_id_check": "known", "pickup_left_by": "foot"}
    assert _checkout(client, w, **checks).status_code == 403

    waiting = client.get(MINE, headers=_h(w["mom"])).json()["passes"][0]
    r = client.post(f"{MINE}/{waiting['id']}/sign", headers=_h(w["mom"]), json={"signature": {"typed_name": "ana ray"}})
    assert r.status_code == 200, r.text
    assert client.get(f"{DESK}/{first.json()['id']}", headers=_h(w["staff"])).json()["status"] == "approved"
    assert ask().json()["status"] == "approved"
    assert client.post(f"{MINE}/{waiting['id']}/decline", headers=_h(w["mom"])).status_code == 409
    assert _checkout(client, w, **checks).status_code == 200


def test_declined_request_cannot_be_used(client, w):
    p = client.post(f"{DESK}/requests", headers=_h(w["staff"]), json={"child_id": str(w["lila"].id), "person_name": "Rosa Diaz"}).json()
    batch = client.get(MINE, headers=_h(w["mom"])).json()["passes"][0]["id"]
    assert client.post(f"{MINE}/{batch}/decline", headers=_h(w["mom"])).json()["status"] == "declined"
    assert _checkout(client, w, pickup_pass_id=p["id"], pickup_id_check="known", pickup_left_by="car").status_code == 403


def test_only_a_guardian_with_pickup_and_custody_can_sign(client, w):
    for who, expected in (("dad", 404), ("gran", 403), ("other", 403), ("staff", 403)):
        assert client.post(MINE, headers=_h(w[who]), json=_body(w["lila"])).status_code == expected, who
    # One child that isn't theirs spoils the whole request.
    assert client.post(MINE, headers=_h(w["mom"]), json=_body(w["lila"], w["zoe"])).status_code == 403


def test_blocked_guardian_cannot_be_named(client, w):
    r = client.post(MINE, headers=_h(w["mom"]), json=_body(w["lila"], name="sam ray"))
    assert r.status_code == 409 and "revoked" not in r.text
    r = client.post(f"{DESK}/requests", headers=_h(w["staff"]), json={"child_id": str(w["lila"].id), "person_name": "Sam Ray"})
    assert r.status_code == 403 and "DO NOT RELEASE" in r.json()["detail"]


def test_pass_stops_working_when_the_signer_loses_pickup(client, db, w):
    code = _signed(client, w)["pickup_code"]
    w["mom_link"].access_level = "restricted"
    db.commit()
    assert client.post(f"{DESK}/lookup", headers=_h(w["staff"]), json={"code": code}).status_code == 404


def test_dates_cancel_and_child_are_enforced(client, w):
    today = date.today()
    later = _signed(client, w, start=today + timedelta(days=1), end=today + timedelta(days=5))
    look = lambda c: client.post(f"{DESK}/lookup", headers=_h(w["staff"]), json={"code": c}).status_code  # noqa: E731
    assert look(later["pickup_code"]) == 404
    for start, end in ((today - timedelta(days=1), today), (today, today + timedelta(days=90)), (today + timedelta(days=2), today)):
        assert client.post(MINE, headers=_h(w["mom"]), json=_body(w["lila"], start=start, end=end)).status_code == 422

    now = _signed(client, w, w["max"])
    pass_id = client.post(f"{DESK}/lookup", headers=_h(w["staff"]), json={"code": now["pickup_code"]}).json()[0]["id"]
    # Max's pass does not release Lila.
    assert _checkout(client, w, pickup_pass_id=pass_id, pickup_id_check="known", pickup_left_by="car").status_code == 403
    assert client.post(f"{MINE}/{now['id']}/cancel", headers=_h(w["mom"])).json()["status"] == "cancelled"
    assert look(now["pickup_code"]) == 404


def test_other_guardian_sees_the_plan_but_not_the_code(client, w):
    _signed(client, w)
    seen = client.get(MINE, headers=_h(w["gran"])).json()
    assert seen["can_sign_for"] == []
    p = seen["passes"][0]
    assert p["person_name"] == "Rosa Diaz" and p["signed_by"] == "Ana Ray"
    assert p["pickup_code"] is None and p["person_phone"] is None
    assert client.post(f"{MINE}/{p['id']}/cancel", headers=_h(w["gran"])).status_code == 403
    assert client.get(MINE, headers=_h(w["other"])).json()["passes"] == []
    assert client.get(MINE, headers=_h(w["dad"])).json()["passes"] == []


@pytest.mark.parametrize("signature", [
    {}, {"strokes": []}, {"strokes": [[[0.5, 0.5]] * 6]}, {"strokes": [[[0.1, 0.5], [2, 2]]]},
    {"typed_name": "Someone Else"}, {**DRAWN, "typed_name": "Ana Ray"},
])
def test_a_real_signature_is_needed(client, w, signature):
    assert client.post(MINE, headers=_h(w["mom"]), json=_body(w["lila"], signature=signature)).status_code == 422


def test_paper_note_needs_a_reason_and_the_staff_password(client, db, w):
    note = {"override_reason": "Signed note from Ana, in the file", "pickup_id_check": "photo_id", "pickup_left_by": "car"}
    assert _checkout(client, w, **note).status_code == 403
    assert _checkout(client, w, **note, override_password="wrong").status_code == 403
    assert _checkout(client, w, **{**note, "override_reason": "ok"}, override_password=STAFF_PASSWORD).status_code == 422
    # A note never gets around a custody block.
    assert _checkout(client, w, **note, override_password=STAFF_PASSWORD, check_out_by_name="Sam Ray").status_code == 403
    r = _checkout(client, w, **note, override_password=STAFF_PASSWORD)
    assert r.status_code == 200 and r.json()["pickup_override_reason"] == note["override_reason"]
    assert db.query(AuditLog).filter(AuditLog.action == "pickup_override").count() == 1
