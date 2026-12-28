# Regression tests for the backend diagnostic pass.
# ============================================

from datetime import datetime, timedelta
from uuid import UUID

from app.core.config import settings
from app.models.cacfp import CACFPAuditLog
from app.models.daily_operations import Activity
from app.models.push import PushNotification
from app.models.user_session import UserSession
from tests.api.v1.endpoints.test_push_notifications import sent, vapid, world

API = settings.API_V1_PREFIX


def test_meal_create_writes_cacfp_audit_with_the_meal(client, db, auth_headers, test_child):
    response = client.post(
        f"{API}/activities/",
        headers=auth_headers,
        json={
            "child_id": str(test_child.id),
            "activity_type": "meal",
            "activity_name": "Lunch",
            "meal_type": "lunch",
            "food_components": {
                "milk": True,
                "grains": "Rice",
                "fruit": "Apple",
                "vegetable": "Carrots",
                "meat_alternate": "Beans",
            },
        },
    )
    assert response.status_code == 201, response.text
    activity_id = UUID(response.json()["id"])
    assert db.query(Activity).filter(Activity.id == activity_id).one()
    audit = db.query(CACFPAuditLog).filter(
        CACFPAuditLog.entity_type == "meal_activity",
        CACFPAuditLog.entity_id == activity_id,
        CACFPAuditLog.action == "create",
    ).one()
    assert audit.performed_by is not None


def test_expired_session_rejects_still_unexpired_access_token(client, db, test_user):
    tokens = client.post(
        f"{API}/auth/login",
        json={"email": "test@example.com", "password": "testpass123"},
    ).json()
    session = db.query(UserSession).filter(UserSession.user_id == test_user.id).one()
    session.expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.commit()
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 401


def test_second_check_in_same_day_is_rejected(client, auth_headers, test_child):
    payload = {
        "child_id": str(test_child.id),
        "check_in_time": "08:00",
        "check_in_by_name": "Jane Johnson",
    }
    first = client.post(f"{API}/attendance/check-in", headers=auth_headers, json=payload)
    assert first.status_code == 201, first.text
    second = client.post(f"{API}/attendance/check-in", headers=auth_headers, json=payload)
    assert second.status_code == 400
    assert "already checked in" in second.json()["detail"].lower()


def test_setup_creates_the_first_admin_once(client, db):
    body = {
        "email": "director@example.com",
        "password": "maple-Tractor-91",
        "first_name": "Dana",
        "last_name": "Director",
    }
    first = client.post(f"{API}/auth/setup", json=body)
    assert first.status_code == 201, first.text
    second = client.post(f"{API}/auth/setup", json={**body, "email": "other@example.com"})
    assert second.status_code == 403


def test_stale_sending_push_is_requeued_and_delivered(client, db, world, vapid, sent):
    from app.services import push
    from tests.api.v1.endpoints.test_push_notifications import _subscribe

    _subscribe(client, world["pa"])
    note = PushNotification(
        user_id=world["pa"].id,
        category="alerts",
        title="Snow day",
        body="We are closed today.",
        url="/",
        send_after=datetime.utcnow() - timedelta(minutes=1),
        status="sending",
        attempts=1,
    )
    db.add(note)
    db.commit()
    db.query(PushNotification).filter(PushNotification.id == note.id).update(
        {"updated_at": datetime.utcnow() - timedelta(minutes=5)},
        synchronize_session=False,
    )
    db.commit()

    stats = push.deliver_due(db)
    db.refresh(note)
    assert stats["sent"] == 1
    assert note.status == "sent"
    assert sent and sent[0]["title"] == "Snow day"


def test_message_inbox_preview_does_not_need_full_history(client, db, world):
    from tests.api.v1.endpoints.test_push_notifications import _headers

    staff = _headers(world["staff"])
    created = client.post(
        f"{API}/messages/threads",
        headers=staff,
        json={
            "parent_id": str(world["parent_a"].id),
            "child_id": str(world["child_a"].id),
            "subject": "Pickup",
            "body": "Please bring a spare set of clothes.",
        },
    )
    assert created.status_code == 201, created.text
    thread_id = created.json()["id"]
    reply = client.post(
        f"{API}/messages/threads/{thread_id}/messages",
        headers=staff,
        json={"body": "Thanks, noted for this afternoon."},
    )
    assert reply.status_code == 201, reply.text
    inbox = client.get(f"{API}/messages/threads", headers=staff).json()
    row = next(t for t in inbox if t["id"] == thread_id)
    assert row["message_count"] == 2
    assert row["last_message_preview"].startswith("Thanks, noted")
