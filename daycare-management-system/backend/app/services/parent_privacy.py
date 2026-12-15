"""
Parent Portal Privacy (#27, #29, #30)
=====================================
Rules for what parents may see, applied only to /parent/* responses.
Staff and admin endpoints are unchanged and keep full detail.

  - Feed delay (#27): an activity reaches parents PARENT_FEED_DELAY_MINUTES
    after it was logged, so staff can fix a mistake first.
  - Other-child redaction (#29): names of other enrolled children are
    replaced with "[another child]" in any free text shown to a parent.
    Name matching can't catch nicknames or "the boy in the red shirt", so any
    record that mentions another child is flagged for staff to double-check.
  - Caregiver display (#30): staff appear as first name + role title only.
    No last name, email, phone, photo or schedule.
"""
import re
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.child import Child

PLACEHOLDER = "[another child]"
LICENSING_STATEMENT = "All of our caregivers meet Illinois DCFS licensing requirements."

ROLE_TITLES = {"admin": "Director", "staff": "Caregiver"}


def feed_cutoff(now: datetime | None = None) -> datetime:
    """Entries created at or before this moment are visible to parents."""
    now = now or datetime.utcnow()
    return now - timedelta(minutes=max(0, settings.PARENT_FEED_DELAY_MINUTES))


def caregiver(user) -> dict | None:
    if user is None:
        return None
    return {"first_name": user.first_name, "role_title": ROLE_TITLES.get(user.role, "Caregiver")}


class Redactor:
    """
    Replaces other children's names in text. Built once per request from all
    children in the program, minus the parent's own children (siblings may
    share a last name with each other, never with redaction).
    """

    def __init__(self, db: Session, own_children):
        own_ids = {c.id for c in own_children}
        own_names = {n.lower() for c in own_children for n in (c.first_name, c.last_name) if n}
        names: set[str] = set()
        for first, last, cid in db.query(Child.first_name, Child.last_name, Child.id).all():
            if cid in own_ids:
                continue
            if first and last:
                names.add(f"{first} {last}")
            for n in (first, last):
                # Skip very short names (high false-positive risk) and names
                # the parent's own children share (e.g. a shared surname).
                if n and len(n) >= 3 and n.lower() not in own_names:
                    names.add(n)
        self._pattern = None
        if names:
            alts = sorted((re.escape(n) for n in names), key=len, reverse=True)
            # A possessive ("Mia's") is redacted with the name.
            self._pattern = re.compile(r"\b(?:" + "|".join(alts) + r")(?:'s)?\b", re.IGNORECASE)

    def redact(self, text):
        """Return (text, number_of_redactions). Non-strings pass through."""
        if not isinstance(text, str) or not text or self._pattern is None:
            return text, 0
        count = 0

        def sub(m):
            nonlocal count
            count += 1
            return PLACEHOLDER + ("'s" if m.group(0).lower().endswith("'s") else "")

        # Collapse "[another child] [another child]" from "First Last" matched separately.
        out = self._pattern.sub(sub, text)
        out = re.sub(re.escape(PLACEHOLDER) + r"(\s+" + re.escape(PLACEHOLDER) + r")+", PLACEHOLDER, out)
        return out, count

    def redact_fields(self, record: dict, fields) -> int:
        total = 0
        for f in fields:
            record[f], n = self.redact(record.get(f))
            total += n
        return total
