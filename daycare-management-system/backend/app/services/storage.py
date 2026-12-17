"""
File storage for uploads (photos)
=================================
Railway's disk is wiped on every deploy, so production keeps uploads in an
S3-compatible bucket (AWS S3, Cloudflare R2, Backblaze B2, MinIO ...).
Development and tests keep using the local ``backend/uploads`` folder.

    STORAGE_BACKEND=local   # default: files under backend/uploads
    STORAGE_BACKEND=s3      # bucket below
    S3_BUCKET=netcare-uploads
    S3_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com   # empty for AWS
    S3_REGION=auto           # "auto" for R2, e.g. us-east-2 for AWS
    S3_ACCESS_KEY_ID=...
    S3_SECRET_ACCESS_KEY=...
    S3_KEY_PREFIX=           # optional folder inside the bucket

Keys are relative paths such as ``activities/ab12.jpg``. The database keeps
storing ``/uploads/<key>`` in photo_url, so rows written before the switch
keep working once their files are copied to the bucket
(``python -m scripts.copy_uploads_to_bucket``).

The bucket must stay private: photos are only ever handed out through the
signed /api/v1/media/<token> links (app/services/media.py), which read the
file through this module.
"""
from __future__ import annotations

import os
from typing import Optional, Protocol

from app.core.config import settings

LOCAL_ROOT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "uploads"
)


def safe_key(key: str | None) -> Optional[str]:
    """Reject empty keys, absolute paths and '..' segments."""
    if not key or key.startswith("/") or "\\" in key:
        return None
    parts = key.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return None
    return key


class Storage(Protocol):
    name: str

    def save(self, key: str, data: bytes, content_type: str | None = None) -> None: ...
    def read(self, key: str) -> Optional[bytes]: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> bool: ...
    def local_path(self, key: str) -> Optional[str]: ...


class LocalStorage:
    name = "local"

    def __init__(self, root: str = LOCAL_ROOT):
        self.root = root

    def _path(self, key: str) -> Optional[str]:
        key = safe_key(key)
        if key is None:
            return None
        root = os.path.realpath(self.root)
        path = os.path.realpath(os.path.join(root, key))
        return path if path.startswith(root + os.sep) else None

    def save(self, key: str, data: bytes, content_type: str | None = None) -> None:
        path = self._path(key)
        if path is None:
            raise ValueError("Invalid storage key")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def local_path(self, key: str) -> Optional[str]:
        path = self._path(key)
        return path if path and os.path.isfile(path) else None

    def exists(self, key: str) -> bool:
        return self.local_path(key) is not None

    def read(self, key: str) -> Optional[bytes]:
        path = self.local_path(key)
        if path is None:
            return None
        with open(path, "rb") as f:
            return f.read()

    def delete(self, key: str) -> bool:
        path = self.local_path(key)
        if path is None:
            return False
        os.remove(path)
        return True


class S3Storage:
    name = "s3"

    def __init__(self, bucket: str, client=None, prefix: str = ""):
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import boto3
            from botocore.config import Config

            self._client = boto3.client(
                "s3",
                endpoint_url=settings.S3_ENDPOINT_URL or None,
                region_name=settings.S3_REGION or None,
                aws_access_key_id=settings.S3_ACCESS_KEY_ID or None,
                aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY or None,
                config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
            )
        return self._client

    def _key(self, key: str) -> str:
        key = safe_key(key)
        if key is None:
            raise ValueError("Invalid storage key")
        return f"{self.prefix}/{key}" if self.prefix else key

    @staticmethod
    def _missing(err) -> bool:
        code = str(getattr(err, "response", {}).get("Error", {}).get("Code", ""))
        return code in ("404", "NoSuchKey", "NotFound")

    def save(self, key: str, data: bytes, content_type: str | None = None) -> None:
        extra = {"ContentType": content_type} if content_type else {}
        self.client.put_object(Bucket=self.bucket, Key=self._key(key), Body=data, **extra)

    def read(self, key: str) -> Optional[bytes]:
        from botocore.exceptions import ClientError

        if safe_key(key) is None:
            return None
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=self._key(key))
        except ClientError as e:
            if self._missing(e):
                return None
            raise
        return obj["Body"].read()

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        if safe_key(key) is None:
            return False
        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key(key))
            return True
        except ClientError as e:
            if self._missing(e):
                return False
            raise

    def delete(self, key: str) -> bool:
        if not self.exists(key):
            return False
        self.client.delete_object(Bucket=self.bucket, Key=self._key(key))
        return True

    def local_path(self, key: str) -> Optional[str]:
        return None


_storage: Optional[Storage] = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        backend = (settings.STORAGE_BACKEND or "local").lower()
        if backend == "s3":
            if not settings.S3_BUCKET:
                raise RuntimeError("STORAGE_BACKEND=s3 needs S3_BUCKET")
            _storage = S3Storage(settings.S3_BUCKET, prefix=settings.S3_KEY_PREFIX)
        elif backend == "local":
            _storage = LocalStorage()
        else:
            raise RuntimeError(f"Unknown STORAGE_BACKEND {backend!r} (use 'local' or 's3')")
    return _storage


def set_storage(storage: Optional[Storage]) -> None:
    """Swap the backend (tests). None resets to the configured one."""
    global _storage
    _storage = storage
