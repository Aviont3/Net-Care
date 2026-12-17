# Durable upload storage (S3/R2) and the daily privacy upkeep job
# ============================================

import io
import uuid
from datetime import date, datetime

import pytest
from botocore.exceptions import ClientError
from PIL import Image

from app.core.config import settings
from app.models.child import Child
from app.models.daily_operations import Activity
from app.services import maintenance_scheduler, media, storage

API = settings.API_V1_PREFIX


class FakeS3Client:
    """Just enough of boto3's S3 client for S3Storage."""

    def __init__(self):
        self.objects: dict[tuple[str, str], dict] = {}

    def _get(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return self.objects[(Bucket, Key)]

    def put_object(self, Bucket, Key, Body, **kw):
        self.objects[(Bucket, Key)] = {"Body": Body, **kw}

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self._get(Bucket, Key)["Body"])}

    def head_object(self, Bucket, Key):
        try:
            return self._get(Bucket, Key)
        except ClientError:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


@pytest.fixture
def bucket():
    client = FakeS3Client()
    s = storage.S3Storage("netcare-test", client=client, prefix="prod")
    storage.set_storage(s)
    yield client
    storage.set_storage(None)


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 80, 40)).save(buf, "PNG")
    return buf.getvalue()


def test_safe_key_rejects_escapes():
    assert storage.safe_key("activities/a.jpg") == "activities/a.jpg"
    for bad in ("", "/etc/passwd", "../x", "a/../b", "a//b", "a\\b", "./a"):
        assert storage.safe_key(bad) is None


def test_s3_storage_round_trip(bucket):
    s = storage.get_storage()
    s.save("activities/x.png", b"abc", content_type="image/png")
    assert ("netcare-test", "prod/activities/x.png") in bucket.objects
    assert s.exists("activities/x.png") and s.read("activities/x.png") == b"abc"
    assert s.read("activities/missing.png") is None and not s.exists("activities/missing.png")
    assert s.delete("activities/x.png") and not s.exists("activities/x.png")
    with pytest.raises(ValueError):
        s.save("../x", b"")


def test_signed_link_serves_from_bucket(client, bucket):
    data = _png()
    storage.get_storage().save("activities/b.png", data)
    r = client.get(media.signed_url("/uploads/activities/b.png"))
    assert r.status_code == 200 and r.content == data
    assert r.headers["content-type"] == "image/png" and "private" in r.headers["cache-control"]

    r = client.get(media.signed_url("/uploads/activities/b.png", viewer_id=uuid.uuid4(), watermark=True))
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content != data

    assert client.get(media.signed_url("/uploads/activities/gone.png")).status_code == 404


def test_photo_upload_goes_to_bucket_and_replaces_old(client, db, bucket, auth_headers, test_user, test_child):
    a = Activity(child_id=test_child.id, activity_date=date.today(), activity_time=datetime.now(),
                 activity_type="play", activity_name="Blocks", logged_by=test_user.id)
    db.add(a)
    db.commit()
    url = f"{API}/activities/{a.id}/photo"
    r = client.post(url, headers=auth_headers, files={"file": ("one.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    db.refresh(a)
    first = media.stored_path(a.photo_url)
    assert first.startswith("activities/") and storage.get_storage().exists(first)
    assert bucket.objects[("netcare-test", f"prod/{first}")]["ContentType"] == "image/png"

    r = client.post(url, headers=auth_headers, files={"file": ("two.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    db.refresh(a)
    second = media.stored_path(a.photo_url)
    assert second != first and storage.get_storage().exists(second)
    assert not storage.get_storage().exists(first)


def test_purge_deletes_from_bucket(db, bucket, test_user):
    storage.get_storage().save("activities/old.png", b"x")
    kid = Child(first_name="Old", last_name="Kid", date_of_birth=date(2020, 1, 1), enrollment_date=date(2023, 1, 1),
                withdrawal_date=date(2026, 1, 1), is_active=False)
    db.add(kid)
    db.flush()
    db.add(Activity(child_id=kid.id, activity_date=date(2025, 12, 1), activity_time=datetime(2025, 12, 1, 10),
                    activity_type="play", activity_name="x", logged_by=test_user.id,
                    photo_url="/uploads/activities/old.png"))
    db.commit()
    result = media.purge_disenrolled_media(db, today=date(2026, 6, 1))
    assert result["files_deleted"] == 1 and not storage.get_storage().exists("activities/old.png")


def test_unknown_backend_fails_loudly(monkeypatch):
    storage.set_storage(None)
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "ftp")
    with pytest.raises(RuntimeError):
        storage.get_storage()
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "s3")
    monkeypatch.setattr(settings, "S3_BUCKET", "")
    with pytest.raises(RuntimeError):
        storage.get_storage()
    storage.set_storage(None)


def test_maintenance_due_once_a_day_after_run_hour(monkeypatch):
    monkeypatch.setattr(settings, "MAINTENANCE_RUN_HOUR", 3)
    monkeypatch.setattr(maintenance_scheduler, "_last_run", None)
    assert not maintenance_scheduler.due(datetime(2026, 12, 16, 2, 59))
    assert maintenance_scheduler.due(datetime(2026, 12, 16, 3, 0))
    monkeypatch.setattr(maintenance_scheduler, "_last_run", date(2026, 12, 16))
    assert not maintenance_scheduler.due(datetime(2026, 12, 16, 23, 0))
    assert maintenance_scheduler.due(datetime(2026, 12, 17, 4, 0))


def test_maintenance_run_once_runs_both_jobs(db, monkeypatch):
    from tests.conftest import TestingSessionLocal
    import app.database

    monkeypatch.setattr(app.database, "SessionLocal", TestingSessionLocal)
    result = maintenance_scheduler.run_once()
    assert result["alerts_created"] == 0 and "logs_purged" in result
    assert result["media"]["children"] == 0
    assert "access_error" not in result and "media_error" not in result


def test_maintenance_scheduler_off_by_default():
    assert settings.MAINTENANCE_SCHEDULER_ENABLED is False
    maintenance_scheduler.start()
    assert not maintenance_scheduler.is_running()
