"""
Media Security (#28)
====================
Uploaded photos are no longer served from a public /uploads folder. Every
image is reached through a signed link that expires (15 minutes by default):

    /api/v1/media/<token>

The token is an HMAC-signed blob naming the stored file, its expiry and, for
parents, the viewing account. Parent copies are watermarked with that
account's short id, so a leaked screenshot can be traced. Staff and admin
links serve the original.

Also here: purging photos 90 days after a child is disenrolled.
"""
import base64
import hashlib
import hmac
import io
import json
import os
import time
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings

UPLOAD_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "uploads")
URL_PREFIX = f"{settings.API_V1_PREFIX}/media/"
LINK_TTL_SECONDS = 15 * 60
PURGE_AFTER_DAYS = 90


def _key() -> bytes:
    return hashlib.sha256(("media:" + settings.SECRET_KEY).encode()).digest()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def stored_path(photo_url: str | None) -> str | None:
    """'/uploads/activities/x.jpg' -> 'activities/x.jpg' (None if not a local upload)."""
    if not photo_url or not photo_url.startswith("/uploads/"):
        return None
    rel = photo_url[len("/uploads/"):]
    return rel if rel and ".." not in rel.split("/") else None


def signed_url(photo_url: str | None, viewer_id=None, watermark: bool = False, ttl: int = LINK_TTL_SECONDS) -> str | None:
    """
    Turn a stored photo_url into an expiring link. Values that are not local
    uploads (already signed, external, empty) pass through unchanged.
    """
    rel = stored_path(photo_url)
    if rel is None:
        return photo_url
    payload = {"p": rel, "e": int(time.time()) + ttl}
    if watermark:
        payload["w"] = str(viewer_id)
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest()[:20])
    return f"{URL_PREFIX}{body}.{sig}"


class MediaError(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


def resolve(token: str) -> tuple[str, str | None]:
    """Verify a token. Returns (absolute file path, watermark id or None)."""
    try:
        body, sig = token.split(".", 1)
        expected = _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest()[:20])
        if not hmac.compare_digest(sig, expected):
            raise MediaError(404, "Not found")
        payload = json.loads(_unb64(body))
    except MediaError:
        raise
    except Exception:
        raise MediaError(404, "Not found")
    if int(payload.get("e", 0)) < time.time():
        raise MediaError(410, "This link has expired. Refresh the page.")
    root = os.path.realpath(UPLOAD_ROOT)
    path = os.path.realpath(os.path.join(root, payload.get("p", "")))
    if not path.startswith(root + os.sep) or not os.path.isfile(path):
        raise MediaError(404, "Not found")
    return path, payload.get("w")


def watermark(path: str, viewer: str) -> bytes:
    """Return a JPEG of the image with a subtle tiled account-id watermark."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    w, h = img.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    size = max(12, min(w, h) // 22)
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:  # older Pillow
        font = ImageFont.load_default()
    text = f"Net Care · {viewer[:8]} · {date.today().isoformat()}"
    step_x, step_y = max(200, size * 18), max(120, size * 7)
    for y in range(-h, 2 * h, step_y):
        for x in range(-w, 2 * w, step_x):
            draw.text((x + (y // step_y % 2) * step_x // 2, y), text, font=font, fill=(255, 255, 255, 48))
    layer = layer.rotate(25, resample=Image.BICUBIC)
    out = Image.alpha_composite(img, layer).convert("RGB")
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def purge_disenrolled_media(db: Session, today: date | None = None, dry_run: bool = False) -> dict:
    """
    Delete activity photos of children disenrolled more than PURGE_AFTER_DAYS
    ago and clear the activity's photo_url. Run daily (scripts/purge_media.py).
    """
    from app.models.child import Child
    from app.models.daily_operations import Activity

    today = today or date.today()
    cutoff = today - timedelta(days=PURGE_AFTER_DAYS)
    child_ids = [
        c.id for c in db.query(Child.id).filter(Child.withdrawal_date.isnot(None), Child.withdrawal_date <= cutoff).all()
    ]
    removed = files = 0
    if child_ids:
        for a in db.query(Activity).filter(Activity.child_id.in_(child_ids), Activity.photo_url.isnot(None)).all():
            rel = stored_path(a.photo_url)
            if rel:
                path = os.path.realpath(os.path.join(UPLOAD_ROOT, rel))
                if path.startswith(os.path.realpath(UPLOAD_ROOT) + os.sep) and os.path.isfile(path):
                    if not dry_run:
                        os.remove(path)
                    files += 1
            if not dry_run:
                a.photo_url = None
            removed += 1
        if not dry_run:
            db.commit()
    return {"children": len(child_ids), "activities_cleared": removed, "files_deleted": files, "dry_run": dry_run}
