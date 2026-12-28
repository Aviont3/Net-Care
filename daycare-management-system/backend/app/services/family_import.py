"""
Family CSV Import
=================
Lets a director switching from another childcare app (brightwheel, Procare,
a spreadsheet) bring children, guardians and emergency contacts over from a
CSV export in one step (#81).

Flow: the same file is sent twice.
  1. preview  -> every row is parsed and validated; nothing is saved
  2. commit   -> the rows that previewed as "create" are saved in one
                 transaction; error and duplicate rows are skipped

Columns are matched by header name against a list of common aliases (case,
spaces, underscores and punctuation ignored). Anything the aliases miss can be
mapped by hand with a {field: header} mapping.
"""
import csv
import io
import re
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.child import Child, ChildParent, EmergencyContact, Parent

MAX_ROWS = 2000
MAX_BYTES = 2 * 1024 * 1024

# field -> (label, aliases). Aliases are compared after _norm().
FIELDS: dict[str, tuple[str, list[str]]] = {
    "child_first_name": ("Child first name", ["first name", "child first name", "student first name", "firstname", "first"]),
    "child_last_name": ("Child last name", ["last name", "child last name", "student last name", "lastname", "last", "surname"]),
    "child_full_name": ("Child full name", ["child name", "student name", "student", "child", "name", "full name"]),
    "date_of_birth": ("Date of birth", ["date of birth", "birth date", "birthdate", "birthday", "dob", "child dob", "student birthdate"]),
    "enrollment_date": ("Enrollment date", ["enrollment date", "enrolment date", "start date", "enrolled on", "enrolled", "admission date", "first day"]),
    "gender": ("Gender", ["gender", "sex"]),
    "allergies": ("Allergies", ["allergies", "allergy", "allergy notes"]),
    "medical_conditions": ("Medical conditions", ["medical conditions", "medical notes", "medical", "health notes", "conditions", "medications"]),
    "dietary_restrictions": ("Dietary restrictions", ["dietary restrictions", "diet", "dietary notes", "food restrictions"]),
}
for n in (1, 2):
    pfx = f"guardian{n}"
    alt = ["parent", "guardian", "primary parent", "primary guardian", "contact"] if n == 1 else ["secondary parent", "secondary guardian", "second parent"]
    names = [f"parent {n}", f"guardian {n}", f"parent{n}", f"guardian{n}"] + alt
    FIELDS[f"{pfx}_first_name"] = (f"Guardian {n} first name", [f"{a} first name" for a in names])
    FIELDS[f"{pfx}_last_name"] = (f"Guardian {n} last name", [f"{a} last name" for a in names])
    FIELDS[f"{pfx}_full_name"] = (f"Guardian {n} full name", [f"{a} name" for a in names] + [a for a in names])
    FIELDS[f"{pfx}_email"] = (f"Guardian {n} email", [f"{a} email" for a in names] + [f"{a} email address" for a in names])
    FIELDS[f"{pfx}_phone"] = (f"Guardian {n} phone", [f"{a} {p}" for a in names for p in ("phone", "phone number", "cell", "cell phone", "mobile", "mobile phone")])
    FIELDS[f"{pfx}_relationship"] = (f"Guardian {n} relationship", [f"{a} relationship" for a in names] + [f"{a} relation" for a in names])
FIELDS["emergency_name"] = ("Emergency contact name", ["emergency contact", "emergency contact name", "emergency name", "emergency contact 1 name", "emergency contact 1"])
FIELDS["emergency_phone"] = ("Emergency contact phone", ["emergency phone", "emergency contact phone", "emergency contact phone number", "emergency contact 1 phone"])
FIELDS["emergency_relationship"] = ("Emergency contact relationship", ["emergency relationship", "emergency contact relationship", "emergency contact 1 relationship"])


def _norm(s: str) -> str:
    s = s.strip().lower().replace("#", " ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\b(parent|guardian|contact) (\d)\b", r"\1\2", s)  # "parent 1" == "parent1"
    return re.sub(r"\s+", " ", s).strip()


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y", "%m-%d-%y", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y", "%d-%b-%Y")


def parse_date(value: str):
    value = (value or "").strip()
    if not value:
        return None
    value = value.split("T")[0].split(" 00:00")[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Can't read date '{value}'. Use YYYY-MM-DD or MM/DD/YYYY.")


def _split_name(full: str) -> tuple[str, str]:
    full = (full or "").strip()
    if "," in full:  # "Last, First"
        last, first = [p.strip() for p in full.split(",", 1)]
        return first, last
    parts = full.split()
    if len(parts) < 2:
        return full, ""
    return " ".join(parts[:-1]), parts[-1]


class ImportFileError(ValueError):
    """The file as a whole can't be read (not a row-level problem)."""


def read_csv(raw: bytes) -> tuple[list[str], list[dict]]:
    if len(raw) > MAX_BYTES:
        raise ImportFileError("File is larger than 2 MB.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    headers = [h for h in (reader.fieldnames or []) if h is not None]
    if not headers:
        raise ImportFileError("The file has no header row.")
    rows = []
    for row in reader:
        if not any((v or "").strip() for k, v in row.items() if k is not None and isinstance(v, str)):
            continue  # blank line
        rows.append({k: (v or "").strip() for k, v in row.items() if k is not None and isinstance(v, str)})
        if len(rows) > MAX_ROWS:
            raise ImportFileError(f"File has more than {MAX_ROWS} rows. Split it into smaller files.")
    return headers, rows


def resolve_mapping(headers: list[str], overrides: dict | None = None) -> dict[str, str]:
    """Return {field: header}. Manual overrides win; then exact alias matches."""
    by_norm = {}
    for h in headers:
        by_norm.setdefault(_norm(h), h)
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for f, h in (overrides or {}).items():
        if f in FIELDS and h in headers:
            mapping[f] = h
            used.add(h)
    # Specific fields before generic ones, so "Parent 1 First Name" is never taken as the child's "First Name".
    for f in sorted(FIELDS, key=lambda k: -max(len(a) for a in FIELDS[k][1])):
        if f in mapping or (overrides and f in overrides):
            continue
        for alias in FIELDS[f][1]:
            h = by_norm.get(_norm(alias))
            if h and h not in used:
                mapping[f] = h
                used.add(h)
                break
    return mapping


@dataclass
class GuardianIn:
    first_name: str
    last_name: str
    email: str | None
    phone: str
    relationship: str


@dataclass
class RowResult:
    row_number: int
    status: str  # create, duplicate, error
    child_name: str = ""
    date_of_birth: str | None = None
    guardians: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    # parsed values kept for commit, not returned to the client
    child: dict | None = None
    guardian_inputs: list[GuardianIn] = field(default_factory=list)
    emergency: dict | None = None

    def public(self) -> dict:
        return {
            "row_number": self.row_number, "status": self.status, "child_name": self.child_name,
            "date_of_birth": self.date_of_birth, "guardians": self.guardians, "messages": self.messages,
        }


def _get(row: dict, mapping: dict, f: str) -> str:
    h = mapping.get(f)
    return row.get(h, "").strip() if h else ""


def _parse_row(n: int, row: dict, mapping: dict, today: date) -> RowResult:
    first, last = _get(row, mapping, "child_first_name"), _get(row, mapping, "child_last_name")
    if not (first and last) and _get(row, mapping, "child_full_name"):
        f2, l2 = _split_name(_get(row, mapping, "child_full_name"))
        first, last = first or f2, last or l2
    res = RowResult(row_number=n, status="create", child_name=f"{first} {last}".strip())
    if not first or not last:
        res.messages.append("Child first and last name are required.")

    dob = enrolled = None
    try:
        dob = parse_date(_get(row, mapping, "date_of_birth"))
        if dob is None:
            res.messages.append("Date of birth is required.")
        elif dob > today:
            res.messages.append("Date of birth is in the future.")
    except ValueError as e:
        res.messages.append(f"Date of birth: {e}")
    try:
        enrolled = parse_date(_get(row, mapping, "enrollment_date")) or today
    except ValueError as e:
        res.messages.append(f"Enrollment date: {e}")
    res.date_of_birth = dob.isoformat() if dob else None

    for g in (1, 2):
        gf, gl = _get(row, mapping, f"guardian{g}_first_name"), _get(row, mapping, f"guardian{g}_last_name")
        if not (gf and gl) and _get(row, mapping, f"guardian{g}_full_name"):
            f2, l2 = _split_name(_get(row, mapping, f"guardian{g}_full_name"))
            gf, gl = gf or f2, gl or l2
        email = _get(row, mapping, f"guardian{g}_email") or None
        phone = _get(row, mapping, f"guardian{g}_phone")
        if not (gf or gl or email or phone):
            continue
        gl = gl or last  # a guardian with only a first name usually shares the child's last name
        if not gf:
            res.messages.append(f"Guardian {g} has contact details but no name.")
            continue
        if not phone:
            res.messages.append(f"Guardian {g} ({gf} {gl}) needs a phone number.")
            continue
        if email and "@" not in email:
            res.messages.append(f"Guardian {g} email '{email}' doesn't look valid.")
            continue
        rel = (_get(row, mapping, f"guardian{g}_relationship") or "guardian").lower()[:50]
        res.guardian_inputs.append(GuardianIn(gf[:100], gl[:100], email.lower()[:255] if email else None, phone[:20], rel))
        res.guardians.append(f"{gf} {gl}")

    ec_name, ec_phone = _get(row, mapping, "emergency_name"), _get(row, mapping, "emergency_phone")
    if ec_name or ec_phone:
        if ec_name and ec_phone:
            res.emergency = {"name": ec_name[:255], "phone_primary": ec_phone[:20],
                             "relationship_type": (_get(row, mapping, "emergency_relationship") or "emergency contact")[:100]}
        else:
            res.messages.append("Emergency contact needs both a name and a phone number.")

    if res.messages:
        res.status = "error"
        return res

    res.child = {
        "first_name": first[:100], "last_name": last[:100], "date_of_birth": dob, "enrollment_date": enrolled,
        "gender": _get(row, mapping, "gender")[:20] or None,
        "allergies": _get(row, mapping, "allergies") or None,
        "medical_conditions": _get(row, mapping, "medical_conditions") or None,
        "dietary_restrictions": _get(row, mapping, "dietary_restrictions") or None,
    }
    return res


def analyze(db: Session, raw: bytes, overrides: dict | None = None, today: date | None = None):
    today = today or date.today()
    headers, rows = read_csv(raw)
    mapping = resolve_mapping(headers, overrides)
    results = [_parse_row(i + 2, r, mapping, today) for i, r in enumerate(rows)]  # +2: header is row 1

    seen: set[tuple] = set()
    for r in results:
        if r.status != "create":
            continue
        key = (r.child["first_name"].lower(), r.child["last_name"].lower(), r.child["date_of_birth"])
        if key in seen:
            r.status = "duplicate"
            r.messages.append("Same child appears earlier in this file.")
            continue
        seen.add(key)
        exists = (
            db.query(Child.id)
            .filter(func.lower(Child.first_name) == key[0], func.lower(Child.last_name) == key[1],
                    Child.date_of_birth == key[2])
            .first()
        )
        if exists:
            r.status = "duplicate"
            r.messages.append("Already in Net Care (same name and date of birth). Skipped.")

    required_missing = []
    if not ({"child_first_name", "child_last_name"} <= mapping.keys() or "child_full_name" in mapping):
        required_missing.append("Child name")
    if "date_of_birth" not in mapping:
        required_missing.append("Date of birth")

    summary = {
        "total_rows": len(results),
        "create": sum(r.status == "create" for r in results),
        "duplicate": sum(r.status == "duplicate" for r in results),
        "error": sum(r.status == "error" for r in results),
    }
    return {
        "headers": headers,
        "mapping": mapping,
        "unmapped_headers": [h for h in headers if h not in mapping.values()],
        "required_missing": required_missing,
        "fields": {k: v[0] for k, v in FIELDS.items()},
        "summary": summary,
        "results": results,
    }


def _find_parent(db: Session, g: GuardianIn, cache: dict) -> Parent | None:
    keys = [("email", g.email)] if g.email else []
    keys.append(("phone", _digits(g.phone), g.last_name.lower()))
    for k in keys:
        if k in cache:
            return cache[k]
    if g.email:
        p = db.query(Parent).filter(func.lower(Parent.email) == g.email).first()
        if p:
            return p
    digits = _digits(g.phone)
    if digits:
        for p in db.query(Parent).filter(func.lower(Parent.last_name) == g.last_name.lower()).all():
            if _digits(p.phone_primary) == digits:
                return p
    return None


def commit(db: Session, analysis: dict, created_by) -> dict:
    """Save every "create" row in one transaction. Siblings share guardian records."""
    cache: dict = {}
    created_children = created_parents = reused_parents = 0
    try:
        for r in analysis["results"]:
            if r.status != "create":
                continue
            child = Child(**r.child, created_by=created_by, is_active=True)
            db.add(child)
            db.flush()
            linked_parents = set()
            for i, g in enumerate(r.guardian_inputs):
                parent = _find_parent(db, g, cache)
                if parent is None:
                    parent = Parent(first_name=g.first_name, last_name=g.last_name, email=g.email,
                                    phone_primary=g.phone, is_primary_contact=(i == 0),
                                    invite_code=secrets.token_urlsafe(32) if g.email else None)
                    db.add(parent)
                    db.flush()
                    created_parents += 1
                else:
                    reused_parents += 1
                if g.email:
                    cache[("email", g.email)] = parent
                cache[("phone", _digits(g.phone), g.last_name.lower())] = parent
                if parent.id in linked_parents:
                    continue
                linked_parents.add(parent.id)
                db.add(ChildParent(child_id=child.id, parent_id=parent.id, relationship_type=g.relationship,
                                   is_primary=(i == 0), has_custody=True, can_pickup=True))
            if r.emergency:
                db.add(EmergencyContact(child_id=child.id, priority_order=1, **r.emergency))
            created_children += 1
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "children_created": created_children,
        "guardians_created": created_parents,
        "guardians_linked_existing": reused_parents,
        "skipped_duplicates": analysis["summary"]["duplicate"],
        "skipped_errors": analysis["summary"]["error"],
    }
