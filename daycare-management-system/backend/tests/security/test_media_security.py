# Media security tests (#28)
# ============================================

import io
import os
import time
import uuid
from datetime import date, datetime, timedelta

import pytest
from PIL import Image

from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.child import Child, ChildParent, Parent
from app.models.daily_operations import Activity
from app.models.user import User
from app.services import media

API = settings.API_V1_PREFIX


@pytest.fixture
def photo():
    os.makedirs(os.path.join(media.UPLOAD_ROOT, "activities"), exist_ok=True)
    name = f"test-{uuid.uuid4().hex}.png"
    path = os.path.join(media.UPLOAD_ROOT, "activities", name)
    Image.new("RGB", (320, 240), (40, 120, 200)).save(path)
    yield f"/uploads/activities/{name}", path
    if os.path.exists(path):
        os.remove(path)


def test_uploads_folder_is_not_public(client, photo):
    assert client.get(photo[0]).status_code == 404


def test_staff_link_serves_original_and_expires(client, photo, monkeypatch):
    url = media.signed_url(photo[0])
    assert url.startswith(f"{API}/media/")
    r = client.get(url)
    assert r.status_code == 200
    with open(photo[1], "rb") as f:
        assert r.content == f.read()
    assert "private" in r.headers["cache-control"]

    later = time.time() + media.LINK_TTL_SECONDS + 5
    monkeypatch.setattr(media.time, "time", lambda: later)
    assert client.get(url).status_code == 410


def test_tampered_or_escaping_tokens_rejected(client, photo):
    url = media.signed_url(photo[0])
    assert client.get(url[:-2] + ("AA" if not url.endswith("AA") else "BB")).status_code == 404
    assert media.signed_url("/uploads/../app/main.py") == "/uploads/../app/main.py"  # not signed
    assert client.get(f"{API}/media/garbage").status_code == 404


def test_parent_link_is_watermarked(client, photo):
    url = media.signed_url(photo[0], viewer_id=uuid.uuid4(), watermark=True)
    r = client.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    img = Image.open(io.BytesIO(r.content))
    assert img.size == (320, 240)
    with open(photo[1], "rb") as f:
        assert r.content != f.read()


def test_activity_responses_carry_signed_links(client, db, auth_headers, test_user, test_child, photo):
    a = Activity(child_id=test_child.id, activity_date=date.today(), activity_time=datetime.now(),
                 activity_type="play", activity_name="Blocks", logged_by=test_user.id, photo_url=photo[0])
    db.add(a)
    db.commit()
    r = client.get(f"{API}/activities/{a.id}", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["photo_url"].startswith(f"{API}/media/")


def test_parent_feed_photo_is_watermarked_link(client, db, photo):
    staff = User(email="t@example.com", password_hash=get_password_hash("pw123456"), first_name="T", last_name="X",
                 role="staff", is_active=True)
    pu = User(email="p@example.com", password_hash=get_password_hash("pw123456"), first_name="P", last_name="Y",
              role="parent", is_active=True)
    db.add_all([staff, pu])
    db.flush()
    kid = Child(first_name="Ivy", last_name="Y", date_of_birth=date(2021, 1, 1), enrollment_date=date(2024, 1, 1), is_active=True)
    par = Parent(first_name="P", last_name="Y", phone_primary="555", user_id=pu.id)
    db.add_all([kid, par])
    db.flush()
    db.add(ChildParent(child_id=kid.id, parent_id=par.id, relationship_type="mother"))
    a = Activity(child_id=kid.id, activity_date=date.today(), activity_time=datetime.now(), activity_type="play",
                 activity_name="Art", logged_by=staff.id, photo_url=photo[0])
    db.add(a)
    db.flush()
    a.created_at = datetime.utcnow() - timedelta(hours=1)
    db.commit()
    hdr = {"Authorization": f"Bearer {create_access_token({'sub': pu.email})}"}
    item = client.get(f"{API}/parent/children/{kid.id}/activities", headers=hdr).json()[0]
    path, viewer = media.resolve(item["photo_url"][len(f"{API}/media/"):])
    assert viewer == str(pu.id)


def test_purge_after_90_days(db, test_user, photo):
    kid = Child(first_name="Old", last_name="Kid", date_of_birth=date(2020, 1, 1), enrollment_date=date(2023, 1, 1),
                withdrawal_date=date(2026, 1, 1), is_active=False)
    db.add(kid)
    db.flush()
    db.add(Activity(child_id=kid.id, activity_date=date(2025, 12, 1), activity_time=datetime(2025, 12, 1, 10),
                    activity_type="play", activity_name="x", logged_by=test_user.id, photo_url=photo[0]))
    db.commit()
    assert media.purge_disenrolled_media(db, today=date(2026, 3, 1))["files_deleted"] == 0  # only 59 days
    result = media.purge_disenrolled_media(db, today=date(2026, 6, 1))
    assert result["files_deleted"] == 1 and not os.path.exists(photo[1])
    assert db.query(Activity).filter(Activity.child_id == kid.id).one().photo_url is None
