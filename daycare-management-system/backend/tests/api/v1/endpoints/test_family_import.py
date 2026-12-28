# Family CSV Import Tests (#81)
# ============================================

import json
from datetime import date

from app.core.config import settings
from app.models.child import Child, ChildParent, EmergencyContact, Parent
from app.services.family_import import parse_date, resolve_mapping

BASE = f"{settings.API_V1_PREFIX}/imports/families"

CSV = (
    "Student First Name,Student Last Name,Birthdate,Enrollment Date,Allergies,"
    "Parent 1 First Name,Parent 1 Last Name,Parent 1 Email,Parent 1 Phone,"
    "Parent 2 Name,Parent 2 Phone,Emergency Contact Name,Emergency Contact Phone\n"
    "Ava,Lopez,03/14/2022,2024-09-01,Peanuts,Maria,Lopez,maria@example.com,555-111-2222,Jose Lopez,555-333-4444,Gran Lopez,555-999-0000\n"
    "Leo,Lopez,2023-06-02,,,Maria,Lopez,MARIA@example.com,(555) 111-2222,,,,\n"
    "Bad,Row,not a date,,,Sam,,,,,,,\n"
    "Ava,Lopez,03/14/2022,,,,,,,,,,\n"
)


def _post(client, headers, path, body=CSV, mapping=None):
    data = {"mapping": json.dumps(mapping)} if mapping else {}
    return client.post(f"{BASE}/{path}", headers=headers, data=data,
                       files={"file": ("export.csv", body.encode(), "text/csv")})


def test_preview_validates_without_saving(client, db, admin_headers):
    r = _post(client, admin_headers, "preview")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["summary"] == {"total_rows": 4, "create": 2, "duplicate": 1, "error": 1}
    assert body["mapping"]["child_first_name"] == "Student First Name"
    assert body["mapping"]["guardian1_first_name"] == "Parent 1 First Name"
    assert body["mapping"]["guardian2_full_name"] == "Parent 2 Name"
    bad = body["results"][2]
    assert bad["status"] == "error" and bad["row_number"] == 4
    assert any("Date of birth" in m for m in bad["messages"])
    assert db.query(Child).count() == 0


def test_commit_creates_family_and_shares_guardians(client, db, admin_headers):
    r = _post(client, admin_headers, "commit")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["children_created"] == 2
    assert body["guardians_created"] == 2          # Maria + Jose
    assert body["guardians_linked_existing"] == 1  # Maria reused for Leo (email match, any case)
    assert body["skipped_errors"] == 1 and body["skipped_duplicates"] == 1

    ava = db.query(Child).filter_by(first_name="Ava").one()
    assert ava.date_of_birth == date(2022, 3, 14) and ava.allergies == "Peanuts"
    assert db.query(Parent).count() == 2
    assert db.query(ChildParent).filter_by(child_id=ava.id).count() == 2
    assert db.query(EmergencyContact).filter_by(child_id=ava.id).one().name == "Gran Lopez"
    maria = db.query(Parent).filter_by(first_name="Maria").one()
    assert maria.email and not maria.invite_code  # an admin sends the invite later

    # Re-importing the same file creates nothing new
    again = _post(client, admin_headers, "commit").json()
    assert again["children_created"] == 0 and again["skipped_duplicates"] == 3


def test_manual_mapping_and_missing_columns(client, admin_headers):
    csv_body = "Kid,Born\nMia Chen,2021-01-05\n"
    r = _post(client, admin_headers, "preview", csv_body)
    assert "Date of birth" in r.json()["required_missing"]
    assert _post(client, admin_headers, "commit", csv_body).status_code == 422

    mapping = {"child_full_name": "Kid", "date_of_birth": "Born"}
    r = _post(client, admin_headers, "commit", csv_body, mapping)
    assert r.status_code == 201, r.text
    assert r.json()["children_created"] == 1


def test_staff_and_anonymous_are_blocked(client, auth_headers):
    assert _post(client, auth_headers, "preview").status_code == 403
    assert client.post(f"{BASE}/preview", files={"file": ("a.csv", b"x", "text/csv")}).status_code in (401, 403)


def test_unreadable_file(client, admin_headers):
    assert _post(client, admin_headers, "preview", "").status_code == 422


def test_helpers():
    assert parse_date("3/4/21") == date(2021, 3, 4)
    assert parse_date("2021-03-04T00:00:00") == date(2021, 3, 4)
    m = resolve_mapping(["First Name", "Last Name", "DOB", "Guardian 1 First Name", "Guardian 1 Last Name"])
    assert m["child_first_name"] == "First Name" and m["guardian1_first_name"] == "Guardian 1 First Name"
