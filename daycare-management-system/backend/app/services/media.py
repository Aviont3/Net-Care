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

Files live in app/services/storage.py (local folder in dev, private S3/R2
bucket in production); photo_url keeps the '/uploads/<key>' form either way.

Also here: purging photos 90 days after a child is disenrolled.
"""
import base64
import hashlib
import hmac
import io
import json
import time
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.storage import LOCAL_ROOT, get_storage, safe_key

UPLOAD_ROOT = LOCAL_ROOT  # local backend's folder (dev and tests)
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
    return safe_key(photo_url[len("/uploads/"):])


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
    """Verify a token. Returns (storage key, watermark id or None)."""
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
    key = safe_key(payload.get("p", ""))
    if key is None or not get_storage().exists(key):
        raise MediaError(404, "Not found")
    return key, payload.get("w")


_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".gif": "GIF", ".webp": "WEBP"}
_MAX_PIXELS = 60_000_000  # above any phone photo; stops tiny files that unpack to gigabytes


class NotAPhoto(ValueError):
    pass


def clean_photo(data: bytes, ext: str) -> bytes:
    """
    Check that an upload really is the kind of photo its name says, and
    return it without hidden details such as GPS location. HEIC files can't
    be rewritten here: they are only checked, and parents never get the
    original of any photo.
    """
    from PIL import Image, ImageOps

    if ext == ".heic":
        if data[4:8] != b"ftyp" or data[8:12] not in (b"heic", b"heix", b"hevc", b"mif1", b"msf1", b"heim", b"heis"):
            raise NotAPhoto
        return data
    fmt = _FORMATS[ext]
    try:
        with Image.open(io.BytesIO(data), formats=list(set(_FORMATS.values()))) as src:
            if src.width * src.height > _MAX_PIXELS:
                raise NotAPhoto
            icc = src.info.get("icc_profile")
            img = ImageOps.exif_transpose(src)
            if fmt == "JPEG" and img.mode != "RGB":
                img = img.convert("RGB")
            clean = Image.new(img.mode, img.size)
            if img.mode == "P":
                img = img.convert("RGBA" if fmt != "JPEG" else "RGB")
                clean = Image.new(img.mode, img.size)
            clean.paste(img)
            out = io.BytesIO()
            clean.save(out, fmt, **({"quality": 90} if fmt in ("JPEG", "WEBP") else {}),
                       **({"icc_profile": icc} if icc and fmt != "GIF" else {}))
    except NotAPhoto:
        raise
    except Exception as e:  # Pillow raises many types on damaged or hostile files
        raise NotAPhoto from e
    return out.getvalue()


def watermark(image: bytes, viewer: str) -> bytes:
    """Return a JPEG of the image with a subtle tiled account-id watermark."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    with Image.open(io.BytesIO(image)) as src:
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
    storage = get_storage()
    if child_ids:
        for a in db.query(Activity).filter(Activity.child_id.in_(child_ids), Activity.photo_url.isnot(None)).all():
            rel = stored_path(a.photo_url)
            if rel and storage.exists(rel):
                if not dry_run:
                    storage.delete(rel)
                files += 1
            if not dry_run:
                a.photo_url = None
            removed += 1
        if not dry_run:
            db.commit()
    return {"children": len(child_ids), "activities_cleared": removed, "files_deleted": files, "dry_run": dry_run}
