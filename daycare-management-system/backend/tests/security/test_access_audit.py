# Record-access audit trail tests (#31)
# ============================================

from datetime import date, datetime, timedelta

from app.core.config import settings
from app.core.security import create_access_token
from app.models.audit import AccessLog, AuditLog
from app.models.child import Child
from app.models.compliance_monitoring import ComplianceAlert
from app.services.access_monitor import BULK, OFF_HOURS, purge_old_access_logs, scan_access

API = settings.API_V1_PREFIX


def test_staff_read_of_a_child_is_logged(client, db, auth_headers, test_user, test_child):
    r = client.get(f"{API}/children/{test_child.id}", headers=auth_headers)
    assert r.status_code == 200
    row = db.query(AccessLog).filter(AccessLog.path == f"{API}/children/{test_child.id}").one()
    assert row.user_id == test_user.id
    assert row.role == "staff"
    assert row.method == "GET"
    assert row.status_code == 200
    assert row.child_id == test_child.id
    assert row.is_sensitive is False


def test_medication_read_is_sensitive_and_tied_to_child(client, db, auth_headers, test_child):
    r = client.get(f"{API}/medications/authorizations/child/{test_child.id}", headers=auth_headers)
    assert r.status_code == 200
    row = db.query(AccessLog).filter(AccessLog.path.like("%/medications/%")).one()
    assert row.is_sensitive is True
    assert row.child_id == test_child.id


def test_anonymous_and_health_calls_are_not_logged(client, db, test_child):
    assert client.get(f"{API}/children/{test_child.id}").status_code == 401
    client.get(f"{API}/health")
    assert db.query(AccessLog).count() == 0


def test_denied_attempts_are_logged_with_their_status(client, db, auth_headers):
    r = client.get(f"{API}/audit/access-log", headers=auth_headers)
    assert r.status_code == 403
    row = db.query(AccessLog).filter(AccessLog.path == f"{API}/audit/access-log").one()
    assert row.status_code == 403


def test_director_reads_and_filters_the_access_log(client, db, auth_headers, admin_headers, test_child):
    client.get(f"{API}/children/{test_child.id}", headers=auth_headers)
    client.get(f"{API}/children/", headers=auth_headers)

    r = client.get(f"{API}/audit/access-log", params={"child_id": str(test_child.id)}, headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert len(body["entries"]) == 1
    assert body["entries"][0]["user_name"]
    assert any(a["requests"] >= 2 for a in body["accounts"])


def _rows(db, user, when, n_children=1, path="/api/v1/children/x", sensitive=False):
    kids = []
    for i in range(n_children):
        kid = Child(first_name=f"K{i}", last_name="Bulk", date_of_birth=date(2021, 1, 1),
                    enrollment_date=date(2024, 1, 1), is_active=True)
        db.add(kid)
        kids.append(kid)
    db.flush()
    for i, kid in enumerate(kids):
        db.add(AccessLog(user_id=user.id, role=user.role, method="GET", path=path, status_code=200,
                         child_id=kid.id, is_sensitive=sensitive, created_at=when + timedelta(seconds=i)))
    db.commit()


def test_bulk_access_raises_one_alert(db, test_user):
    now = datetime(2026, 12, 15, 18, 0)  # noon in Chicago
    _rows(db, test_user, now - timedelta(minutes=30), n_children=settings.ACCESS_ALERT_BULK_CHILDREN)
    created = scan_access(db, now=now)
    assert [a.alert_type for a in created] == [BULK]
    assert created[0].entity_id == test_user.id
    assert scan_access(db, now=now) == []  # safe to re-run
    assert db.query(ComplianceAlert).filter_by(alert_type=BULK).count() == 1


def test_normal_day_raises_nothing(db, test_user):
    now = datetime(2026, 12, 15, 18, 0)
    _rows(db, test_user, now - timedelta(hours=2), n_children=5, path="/api/v1/medications/x", sensitive=True)
    assert scan_access(db, now=now) == []


def test_off_hours_medical_access_raises_alert(db, test_user):
    now = datetime(2026, 12, 15, 18, 0)
    three_am_chicago = datetime(2026, 12, 15, 9, 0)  # 09:00 UTC = 03:00 CST
    _rows(db, test_user, three_am_chicago, path="/api/v1/medications/authorizations/child/x", sensitive=True)
    created = scan_access(db, now=now)
    assert [a.alert_type for a in created] == [OFF_HOURS]
    assert "03:00 AM" in created[0].description


def test_purge_keeps_three_years(db, test_user):
    now = datetime(2026, 12, 15)
    db.add_all([
        AccessLog(user_id=test_user.id, method="GET", path="/old", status_code=200,
                  created_at=now - timedelta(days=settings.ACCESS_LOG_RETENTION_DAYS + 1)),
        AccessLog(user_id=test_user.id, method="GET", path="/recent", status_code=200,
                  created_at=now - timedelta(days=700)),
    ])
    db.commit()
    assert purge_old_access_logs(db, now=now) == 1
    assert [r.path for r in db.query(AccessLog).all()] == ["/recent"]


def test_sign_out_everywhere_ends_sessions(client, db, auth_headers, admin_headers, test_user, test_admin):
    assert client.get(f"{API}/children/", headers=auth_headers).status_code == 200
    r = client.post(f"{API}/audit/users/{test_user.id}/sign-out-everywhere", headers=admin_headers)
    assert r.status_code == 204
    assert client.get(f"{API}/children/", headers=auth_headers).status_code == 401
    assert db.query(AuditLog).filter_by(action="sign_out_everywhere", entity_id=test_user.id).count() == 1
    # A new sign-in works again, but staff cannot end other people's sessions.
    fresh = {"Authorization": f"Bearer {create_access_token({'sub': test_user.email})}"}
    assert client.get(f"{API}/children/", headers=fresh).status_code == 200
    r = client.post(f"{API}/audit/users/{test_admin.id}/sign-out-everywhere", headers=fresh)
    assert r.status_code == 403
