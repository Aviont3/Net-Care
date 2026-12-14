# Full Data Export Tests
# ============================================

import csv
import io
import zipfile

from app.core.config import settings

URL = f"{settings.API_V1_PREFIX}/data-export/full"


def _open(resp) -> zipfile.ZipFile:
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/zip"
    assert "attachment" in resp.headers["content-disposition"]
    return zipfile.ZipFile(io.BytesIO(resp.content))


def _rows(zf, name):
    return list(csv.DictReader(io.StringIO(zf.read(name).decode())))


def test_admin_gets_every_table(client, admin_headers, test_child_with_parent):
    zf = _open(client.get(URL, headers=admin_headers))
    names = set(zf.namelist())
    assert {"README.txt", "children.csv", "parents.csv", "child_parents.csv", "attendance.csv",
            "activities.csv", "users.csv"} <= names
    children = _rows(zf, "children.csv")
    assert len(children) == 1
    assert children[0]["id"] == str(test_child_with_parent.id)


def test_credentials_are_excluded(client, admin_headers, test_parent):
    zf = _open(client.get(URL, headers=admin_headers))
    users_header = next(csv.reader(io.StringIO(zf.read("users.csv").decode())))
    parents_header = next(csv.reader(io.StringIO(zf.read("parents.csv").decode())))
    pickup_header = next(csv.reader(io.StringIO(zf.read("authorized_pickup.csv").decode())))
    assert "password_hash" not in users_header and "email" in users_header
    assert "invite_code" not in parents_header and "checkin_code" not in parents_header
    assert "password_hint" not in pickup_header and "requires_password" in pickup_header
    assert b"$2b$" not in b"".join(zf.read(n) for n in zf.namelist())  # no bcrypt hash anywhere


def test_staff_cannot_export(client, auth_headers):
    assert client.get(URL, headers=auth_headers).status_code == 403


def test_requires_login(client):
    assert client.get(URL).status_code in (401, 403)
