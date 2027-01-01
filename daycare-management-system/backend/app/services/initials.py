"""Validate pickup initials. Initials acknowledge a release; they do not authorize it."""

import re
import unicodedata
from typing import Optional

from fastapi import HTTPException, status

STATEMENT_VERSION = "v1"
OVERRIDE_REASONS = ("paper", "unable", "school", "emergency", "refused", "forgot", "other")
NOTE_REQUIRED = ("emergency", "refused", "other")
SOURCES = ("kiosk", "kiosk_qr", "staff_attendance")


def typed_initials(value: Optional[str]) -> str:
    text = (value or "").strip()
    letters = [ch for ch in text if unicodedata.category(ch).startswith("L")]
    if not (1 <= len(letters) <= 6) or any(not (unicodedata.category(ch).startswith("L") or ch in " .'-") for ch in text):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Type 1 to 6 letters for the initials.",
        )
    return text


def drawn_initials(strokes) -> list:
    if not isinstance(strokes, list) or not strokes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Draw the initials, or type them instead.")
    points = 0
    span = 0.0
    for stroke in strokes:
        if not isinstance(stroke, list) or len(stroke) < 2:
            continue
        points += len(stroke)
        xs = [p[0] for p in stroke if isinstance(p, (list, tuple)) and len(p) == 2]
        ys = [p[1] for p in stroke if isinstance(p, (list, tuple)) and len(p) == 2]
        if xs and ys:
            span = max(span, max(xs) - min(xs), max(ys) - min(ys))
    # A single tap has no travel. A narrow letter such as "I" still spans the box.
    if points < 4 or span < 0.04:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Draw the initials, or type them instead.",
        )
    return strokes


def require_override_note(reason: str, note: Optional[str]) -> Optional[str]:
    cleaned = (note or "").strip()
    if reason in NOTE_REQUIRED and len(cleaned) < 3:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Add a short note for this override.")
    return cleaned or None


_SAFE_DEVICE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


def clean_device_id(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    if not _SAFE_DEVICE.match(value):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Device id is not valid.")
    return value
