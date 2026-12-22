# Push notifications (#38): subscriptions, preferences, who gets which push,
# custody and feed-delay rules, and delivery.
# ============================================

import base64
import json
from datetime import date, datetime, timedelta

import pytest

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.child import Child, ChildParent, Parent
from app.models.daily_operations import Activity
from app.models.push import NotificationPreference, PushNotification, PushSubscription
from app.models.user import User
from app.services import push

API = settings.API_V1_PREFIX
FCM = "https://fcm.googleapis.com/fcm/send/"


def _headers(user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': user.email})}"}


def _user(db, email, role, first="Pat"):
    u = User(email=email, password_hash=get_password_hash("password123"), first_name=first,
             last_name="Tester", role=role, is_active=True)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _client_keys():
    """A real browser-style subscription key pair (P-256 public key + 16-byte auth)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {"p256dh": _b64(pub), "auth": _b64(b"0123456789abcdef")}


@pytest.fixture
def vapid(monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    monkeypatch.setattr(settings, "VAPID_PUBLIC_KEY", _b64(pub))
    monkeypatch.setattr(settings, "VAPID_PRIVATE_KEY", _b64(k.private_numbers().private_value.to_bytes(32, "big")))
    return settings.VAPID_PUBLIC_KEY


@pytest.fixture
def sent(monkeypatch):
    """Capture pushes instead of calling the push service."""
    out = []

    def fake_send(sub, payload):
        out.append({"endpoint": sub.endpoint, "user_id": sub.user_id, **payload})

    monkeypatch.setattr(push, "_send", fake_send)
    return out


@pytest.fixture
def world(db):
    admin = _user(db, "director@example.com", "admin", "Dana")
    staff = _user(db, "teacher@example.com", "staff", "Mia")
    pa = _user(db, "parent.a@example.com", "parent", "Ana")
    pb = _user(db, "parent.b@example.com", "parent", "Ben")
    prev = _user(db, "revoked@example.com", "parent", "Rex")
    child_a = Child(first_name="Lila", last_name="Alpha", date_of_birth=date(2021, 3, 1),
                    enrollment_date=date(2024, 1, 10), is_active=True)
    child_b = Child(first_name="Omar", last_name="Bravo", date_of_birth=date(2021, 3, 1),
                    enrollment_date=date(2024, 1, 10), is_active=True)
    parent_a = Parent(first_name="Ana", last_name="Alpha", email=pa.email, phone_primary="555-0100", user_id=pa.id)
    parent_b = Parent(first_name="Ben", last_name="Bravo", email=pb.email, phone_primary="555-0101", user_id=pb.id)
    parent_r = Parent(first_name="Rex", last_name="Alpha", email=prev.email, phone_primary="555-0199", user_id=prev.id)
    db.add_all([child_a, child_b, parent_a, parent_b, parent_r])
    db.flush()
    db.add_all([
        ChildParent(child_id=child_a.id, parent_id=parent_a.id, relationship_type="mother", access_level="full"),
        ChildParent(child_id=child_b.id, parent_id=parent_b.id, relationship_type="father", access_level="full"),
        ChildParent(child_id=child_a.id, parent_id=parent_r.id, relationship_type="father", access_level="revoked"),
    ])
    db.commit()
    w = dict(admin=admin, staff=staff, pa=pa, pb=pb, prev=prev, child_a=child_a, child_b=child_b,
             parent_a=parent_a, parent_b=parent_b)
    return w


def _subscribe(client, user, n=1):
    path = "/parent/notifications" if user.role == "parent" else "/notifications"
    r = client.post(f"{API}{path}/subscriptions", headers=_headers(user),
                    json={"endpoint": f"{FCM}{user.email}-{n}", "keys": _client_keys()})
    assert r.status_code == 201, r.text
    return r.json()


def _deliver(db, minutes=0):
    return push.deliver_due(db, now=datetime.utcnow() + timedelta(minutes=minutes))


def _everyone(client, world):
    for k in ("admin", "staff", "pa", "pb", "prev"):
        _subscribe(client, world[k])


# ── Settings endpoints ───────────────────────────────────────────────────

class TestSettings:
    def test_off_without_vapid_keys(self, client, world):
        r = client.get(f"{API}/parent/notifications", headers=_headers(world["pa"]))
        assert r.status_code == 200
        assert r.json()["enabled"] is False
        assert r.json()["public_key"] is None
        r = client.post(f"{API}/parent/notifications/subscriptions", headers=_headers(world["pa"]),
                        json={"endpoint": FCM + "x" * 20, "keys": _client_keys()})
        assert r.status_code == 409

    def test_nothing_queued_without_vapid_keys(self, client, db, world):
        r = client.post(f"{API}/attendance/check-in", headers=_headers(world["staff"]), json={
            "child_id": str(world["child_a"].id), "check_in_time": "08:05", "check_in_by_name": "Ana"})
        assert r.status_code == 201
        assert db.query(PushNotification).count() == 0

    def test_parent_status_lists_parent_categories(self, client, world, vapid):
        body = client.get(f"{API}/parent/notifications", headers=_headers(world["pa"])).json()
        assert body["enabled"] is True and body["public_key"] == vapid
        assert set(body["preferences"]) == {"checkin", "incidents", "messages", "alerts", "daily_updates"}
        assert all(body["preferences"].values())

    def test_staff_status_lists_staff_categories(self, client, world, vapid):
        body = client.get(f"{API}/notifications", headers=_headers(world["staff"])).json()
        assert set(body["preferences"]) == {"messages", "absences"}

    def test_parent_cannot_use_staff_router_and_staff_cannot_use_parent_router(self, client, world, vapid):
        assert client.get(f"{API}/notifications", headers=_headers(world["pa"])).status_code == 403
        assert client.get(f"{API}/parent/notifications", headers=_headers(world["staff"])).status_code == 403

    def test_subscribe_and_unsubscribe(self, client, db, world, vapid):
        assert _subscribe(client, world["pa"])["devices"] == 1
        r = client.post(f"{API}/parent/notifications/subscriptions/remove", headers=_headers(world["pa"]),
                        json={"endpoint": f"{FCM}{world['pa'].email}-1"})
        assert r.json()["devices"] == 0

    def test_only_known_push_services_accepted(self, client, world, vapid):
        for bad in ("http://fcm.googleapis.com/fcm/send/abc", "https://169.254.169.254/latest/meta-data",
                    "https://evil.example.com/fcm.googleapis.com", "https://fcm.googleapis.com.evil.io/x"):
            r = client.post(f"{API}/parent/notifications/subscriptions", headers=_headers(world["pa"]),
                            json={"endpoint": bad, "keys": _client_keys()})
            assert r.status_code == 422, bad
        for good in ("https://web.push.apple.com/QABC", "https://updates.push.services.mozilla.com/wpush/v2/abc"):
            assert push.endpoint_allowed(good)

    def test_shared_device_moves_to_new_user(self, client, db, world, vapid):
        endpoint = FCM + "shared-tablet-123"
        for u in (world["pa"], world["pb"]):
            client.post(f"{API}/parent/notifications/subscriptions", headers=_headers(u),
                        json={"endpoint": endpoint, "keys": _client_keys()})
        subs = db.query(PushSubscription).all()
        assert len(subs) == 1 and subs[0].user_id == world["pb"].id

    def test_cannot_remove_someone_elses_device(self, client, db, world, vapid):
        _subscribe(client, world["pa"])
        client.post(f"{API}/parent/notifications/subscriptions/remove", headers=_headers(world["pb"]),
                    json={"endpoint": f"{FCM}{world['pa'].email}-1"})
        assert db.query(PushSubscription).count() == 1

    def test_preferences_save(self, client, world, vapid):
        r = client.put(f"{API}/parent/notifications/preferences", headers=_headers(world["pa"]),
                       json={"daily_updates": False, "absences": False})
        assert r.status_code == 200
        prefs = r.json()["preferences"]
        assert prefs["daily_updates"] is False and prefs["checkin"] is True
        assert "absences" not in prefs

    def test_test_push(self, client, world, vapid, sent):
        _subscribe(client, world["pa"])
        r = client.post(f"{API}/parent/notifications/test", headers=_headers(world["pa"]))
        assert r.status_code == 200 and r.json()["devices"] == 1
        assert sent[0]["title"] == "Notifications are on"


# ── Who gets what ────────────────────────────────────────────────────────

class TestEvents:
    def test_check_in_and_out_reach_allowed_guardians_only(self, client, db, world, vapid, sent):
        _everyone(client, world)
        r = client.post(f"{API}/attendance/check-in", headers=_headers(world["staff"]), json={
            "child_id": str(world["child_a"].id), "check_in_time": "08:05", "check_in_by_name": "Ana"})
        assert r.status_code == 201
        _deliver(db)
        assert [s["user_id"] for s in sent] == [world["pa"].id]  # not the revoked guardian, not family B
        assert sent[0]["title"] == "Lila was checked in"
        assert "8:05 AM" in sent[0]["body"]

        r = client.patch(f"{API}/attendance/{r.json()['id']}/check-out", headers=_headers(world["staff"]),
                         json={"check_out_time": "17:30", "check_out_by_name": "Ana Alpha"})
        assert r.status_code == 200
        _deliver(db)
        assert sent[-1]["title"] == "Lila was checked out" and sent[-1]["user_id"] == world["pa"].id

    def test_preference_off_means_no_push(self, client, db, world, vapid, sent):
        _subscribe(client, world["pa"])
        client.put(f"{API}/parent/notifications/preferences", headers=_headers(world["pa"]), json={"checkin": False})
        client.post(f"{API}/attendance/check-in", headers=_headers(world["staff"]), json={
            "child_id": str(world["child_a"].id), "check_in_time": "08:05", "check_in_by_name": "Ana"})
        _deliver(db)
        assert sent == []

    def test_incident_pushes_only_once_parent_notified(self, client, db, world, vapid, sent):
        _everyone(client, world)
        r = client.post(f"{API}/incidents/", headers=_headers(world["staff"]), json={
            "child_id": str(world["child_a"].id), "incident_date": date.today().isoformat(),
            "incident_time": "10:00", "incident_type": "injury", "description": "Scraped knee on the slide",
            "circumstances": "Outdoor play", "action_taken": "Cleaned and bandaged"})
        assert r.status_code == 201
        _deliver(db)
        assert sent == []
        rid = r.json()["id"]
        client.patch(f"{API}/incidents/{rid}/notify-parent", headers=_headers(world["staff"]),
                     params={"notification_method": "phone"})
        _deliver(db)
        assert len(sent) == 1 and sent[0]["user_id"] == world["pa"].id
        assert sent[0]["title"] == "Incident report for Lila"
        assert "knee" not in sent[0]["body"]  # details stay behind sign-in
        # Marking again does not push twice.
        client.patch(f"{API}/incidents/{rid}/notify-parent", headers=_headers(world["staff"]),
                     params={"notification_method": "email"})
        _deliver(db)
        assert len(sent) == 1

    def test_feed_entry_waits_for_feed_delay_and_collapses(self, client, db, world, vapid, sent):
        _everyone(client, world)
        for name in ("Lunch", "Nap"):
            r = client.post(f"{API}/activities/", headers=_headers(world["staff"]), json={
                "child_id": str(world["child_a"].id), "activity_date": date.today().isoformat(),
                "activity_time": datetime.now().isoformat(), "activity_type": "nap", "activity_name": name})
            assert r.status_code == 201, r.text
        _deliver(db)
        assert sent == []  # still inside the 5-minute feed delay
        _deliver(db, minutes=settings.PARENT_FEED_DELAY_MINUTES + 1)
        assert len(sent) == 1 and sent[0]["user_id"] == world["pa"].id
        assert sent[0]["title"] == "New update for Lila"

    def test_deleted_feed_entry_is_not_announced(self, client, db, world, vapid, sent):
        _subscribe(client, world["pa"])
        r = client.post(f"{API}/activities/", headers=_headers(world["staff"]), json={
            "child_id": str(world["child_a"].id), "activity_date": date.today().isoformat(),
            "activity_time": datetime.now().isoformat(), "activity_type": "play", "activity_name": "Blocks"})
        client.delete(f"{API}/activities/{r.json()['id']}", headers=_headers(world["staff"]))
        stats = _deliver(db, minutes=settings.PARENT_FEED_DELAY_MINUTES + 1)
        assert sent == [] and stats["skipped"] == 1

    def test_revoked_before_delivery_gets_nothing(self, client, db, world, vapid, sent):
        _subscribe(client, world["pa"])
        client.post(f"{API}/attendance/check-in", headers=_headers(world["staff"]), json={
            "child_id": str(world["child_a"].id), "check_in_time": "08:05", "check_in_by_name": "Ana"})
        link = db.query(ChildParent).filter(ChildParent.parent_id == world["parent_a"].id).first()
        link.access_level = "revoked"
        db.commit()
        _deliver(db)
        assert sent == []

    def test_staff_message_pushes_parent_without_message_text(self, client, db, world, vapid, sent):
        _everyone(client, world)
        r = client.post(f"{API}/messages/threads", headers=_headers(world["staff"]), json={
            "parent_id": str(world["parent_a"].id), "child_id": str(world["child_a"].id),
            "subject": "Field trip", "body": "Lila needs a sack lunch tomorrow"})
        assert r.status_code == 201, r.text
        _deliver(db)
        assert [s["user_id"] for s in sent] == [world["pa"].id]
        assert "sack lunch" not in sent[0]["body"] and "sack lunch" not in sent[0]["title"]

    def test_parent_message_and_absence_push_staff(self, client, db, world, vapid, sent):
        _everyone(client, world)
        r = client.post(f"{API}/parent/messages/threads", headers=_headers(world["pa"]),
                        json={"subject": "Pickup", "body": "Grandma picks up today", "child_id": str(world["child_a"].id)})
        assert r.status_code == 201, r.text
        _deliver(db)
        assert {s["user_id"] for s in sent} == {world["admin"].id, world["staff"].id}
        sent.clear()
        d = date.today() + timedelta(days=1)
        r = client.post(f"{API}/parent/absences", headers=_headers(world["pa"]),
                        json={"child_id": str(world["child_a"].id), "start_date": d.isoformat(), "reason": "sick"})
        assert r.status_code == 201, r.text
        _deliver(db)
        assert {s["user_id"] for s in sent} == {world["admin"].id, world["staff"].id}
        assert sent[0]["title"] == "Lila will be out"

    def test_alert_reaches_every_allowed_family(self, client, db, world, vapid, sent):
        _everyone(client, world)
        r = client.post(f"{API}/announcements/", headers=_headers(world["admin"]),
                        json={"title": "Snow day", "content": "We are closed today.", "category": "closure"})
        assert r.status_code == 201, r.text
        _deliver(db)
        assert {s["user_id"] for s in sent} == {world["pa"].id, world["pb"].id}  # not revoked-only guardian, not staff

    def test_future_alert_waits_for_its_day(self, client, db, world, vapid, sent):
        _subscribe(client, world["pa"])
        client.post(f"{API}/announcements/", headers=_headers(world["admin"]), json={
            "title": "Picture day", "content": "Wear something bright!",
            "announcement_date": (date.today() + timedelta(days=3)).isoformat()})
        _deliver(db)
        assert sent == []
        _deliver(db, minutes=4 * 24 * 60)
        assert len(sent) == 1


# ── Delivery ─────────────────────────────────────────────────────────────

class TestDelivery:
    def test_expired_device_is_removed(self, client, db, world, vapid, monkeypatch):
        _subscribe(client, world["pa"])

        def gone(sub, payload):
            raise push.PushGone()

        monkeypatch.setattr(push, "_send", gone)
        assert push.send_to_user(db, world["pa"].id, {"title": "x"}) == 0
        assert db.query(PushSubscription).count() == 0

    def test_real_encryption_path(self, client, db, world, vapid, monkeypatch):
        """pywebpush encrypts with our key format and signs a VAPID header."""
        _subscribe(client, world["pa"])
        calls = []

        class Resp:
            status_code = 201
            text = ""
            headers = {}

        def fake_post(url, data=None, headers=None, timeout=None, **kw):
            calls.append((url, headers, data))
            return Resp()

        import requests
        monkeypatch.setattr(requests, "post", fake_post)
        assert push.send_to_user(db, world["pa"].id, {"title": "Hello", "body": "World", "url": "/parent"}) == 1
        url, headers, data = calls[0]
        assert url.startswith(FCM)
        assert headers["Authorization"].startswith("vapid t=")
        assert headers["Content-Encoding"] == "aes128gcm"
        assert b"Hello" not in data  # payload is encrypted

    def test_old_rows_are_cleaned_up(self, client, db, world, vapid, sent):
        _subscribe(client, world["pa"])
        push.queue(db, [world["pa"].id], "alerts", "Hi")
        _deliver(db)
        assert db.query(PushNotification).count() == 1
        _deliver(db, minutes=8 * 24 * 60)
        assert db.query(PushNotification).count() == 0
