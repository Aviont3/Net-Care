# Licensing-Visit-Ready Report Tests (#83)
# ============================================

from datetime import date, datetime, time, timedelta

from app.core.config import settings
from app.models.compliance import EnrollmentForm, ImmunizationRecord, StaffCredential
from app.models.daily_operations import Attendance
from app.models.health_safety import IncidentReport, MedicationAuthorization
from app.services.licensing_report import REQUIRED_CREDENTIALS, licensing_report

URL = f"{settings.API_V1_PREFIX}/licensing/visit-report"
TODAY = date(2026, 12, 15)


def _checks(report):
    return {c["key"]: c for s in report["sections"] for c in s["checks"]}


def _all_good(db, child, admin, user):
    db.add(EnrollmentForm(child_id=child.id, enrollment_date=date(2025, 9, 1), is_complete=True,
                          parent_signed_at=datetime(2025, 9, 1)))
    db.add(ImmunizationRecord(child_id=child.id, vaccine_name="MMR", administration_date=date(2024, 1, 1),
                              expiration_date=date(2028, 1, 1)))
    for u in (admin, user):
        for c in REQUIRED_CREDENTIALS:
            db.add(StaffCredential(user_id=u.id, credential_type=c, issue_date=date(2026, 1, 1),
                                   expiration_date=date(2027, 12, 31)))
    db.add(Attendance(child_id=child.id, attendance_date=TODAY - timedelta(days=2), check_in_time=time(8),
                      check_out_time=time(17), check_in_by_name="Parent", recorded_by=admin.id))
    db.commit()


def test_clean_records_are_ready(client, db, admin_headers, test_admin, test_user, test_child):
    _all_good(db, test_child, test_admin, test_user)
    report = licensing_report(db, today=TODAY)
    assert report["failing"] == 0 and report["warnings"] == 0, [c for c in _checks(report).values() if c["status"] != "pass"]
    assert report["ready"] is True
    r = client.get(URL, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert {s["key"] for s in r.json()["sections"]} == {"children", "staff", "attendance", "incidents", "medications", "alerts"}


def test_problems_are_flagged(db, test_admin, test_user, test_child):
    # No enrollment form or immunizations; staff missing everything but an expired CPR for admin
    db.add(StaffCredential(user_id=test_admin.id, credential_type="CPR", issue_date=date(2024, 1, 1),
                           expiration_date=date(2026, 1, 1)))
    db.add(StaffCredential(user_id=test_admin.id, credential_type="First Aid", issue_date=date(2025, 1, 1),
                           expiration_date=TODAY + timedelta(days=10)))
    db.add(Attendance(child_id=test_child.id, attendance_date=TODAY - timedelta(days=1), check_in_time=time(8),
                      check_in_by_name="Parent", recorded_by=test_admin.id))
    db.add(IncidentReport(child_id=test_child.id, incident_date=TODAY - timedelta(days=5), incident_time=time(10),
                          incident_type="injury", description="Fell", circumstances="Playground", action_taken="Ice",
                          parent_notified=False, dcfs_notification_required=True, reported_by=test_admin.id))
    db.add(MedicationAuthorization(child_id=test_child.id, medication_name="Inhaler", dosage="2 puffs",
                                   frequency="as needed", administration_instructions="Asthma", start_date=date(2026, 1, 1),
                                   end_date=date(2026, 6, 1), is_active=True))
    db.commit()

    c = _checks(licensing_report(db, today=TODAY))
    assert c["enrollment_forms"]["status"] == "fail"
    assert c["immunizations_on_file"]["status"] == "fail"
    assert c["credentials_on_file"]["status"] == "fail"
    assert [(i["credential"], i["expired_on"]) for i in c["credentials_current"]["items"]] == [("CPR", "2026-01-01")]
    assert c["credentials_expiring"]["status"] == "warn"
    assert c["sign_out"]["count"] == 1
    assert c["parent_notified"]["status"] == "fail"
    assert c["dcfs_notified"]["status"] == "fail"
    assert c["staff_signed"]["status"] == "warn"
    assert c["parent_signed"]["status"] == "fail"
    assert c["not_past_end"]["status"] == "warn"


def test_renewed_credential_counts(db, test_admin, test_child):
    db.add(StaffCredential(user_id=test_admin.id, credential_type="CPR", issue_date=date(2024, 1, 1),
                           expiration_date=date(2026, 1, 1)))
    db.add(StaffCredential(user_id=test_admin.id, credential_type="CPR", issue_date=date(2026, 1, 1),
                           expiration_date=date(2028, 1, 1)))
    db.commit()
    c = _checks(licensing_report(db, today=TODAY))
    assert all(i["credential"] != "CPR" for i in c["credentials_current"]["items"])


def test_parents_cannot_read(client):
    assert client.get(URL).status_code in (401, 403)


def test_same_day_check_in_counts_in_last_30_days(client, db, admin_headers, test_admin, test_child):
    """Today's check-ins belong in the 30-day window (center-local date, inclusive)."""
    today = date.today()
    db.add(Attendance(child_id=test_child.id, attendance_date=today, check_in_time=time(8),
                      check_out_time=time(17), check_in_by_name="Parent", recorded_by=test_admin.id))
    db.commit()

    report = licensing_report(db, today=today)
    attendance = next(s for s in report["sections"] if s["key"] == "attendance")
    assert attendance["summary"] == "1 check-ins in the last 30 days"

    r = client.get(URL, headers=admin_headers)
    assert r.status_code == 200, r.text
    api_attendance = next(s for s in r.json()["sections"] if s["key"] == "attendance")
    assert api_attendance["summary"] == "1 check-ins in the last 30 days"
