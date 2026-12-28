"""
Licensing-Visit-Ready Report (#83)
==================================
One read-only report a provider can open (and print) before an Illinois DCFS
licensing visit. It pulls together records Net Care already keeps and says,
section by section, what is in order and what needs attention.

Sections and checks:
  Children     - enrollment form complete and signed
               - immunization records on file and not expired
  Staff        - required credentials on file and current
                 (newest record per credential type counts)
               - credentials expiring within 30 days (warning)
  Attendance   - sign-out recorded for every check-in (last 30 days)
  Incidents    - parents notified, DCFS notified where required,
                 staff signature on file (last 12 months)
  Medications  - active authorizations signed by a parent and not past end date
  Alerts       - open high or critical compliance alerts

Nothing is written. The report states the records Net Care holds; it is not
a legal determination of compliance.
"""
import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models.child import Child
from app.models.compliance import EnrollmentForm, ImmunizationRecord, StaffCredential
from app.models.compliance_monitoring import ComplianceAlert
from app.models.daily_operations import Attendance
from app.models.health_safety import IncidentReport, MedicationAuthorization
from app.models.user import User
from app.services.access_monitor import ACCESS_ALERT_TYPES

PASS, WARN, FAIL = "pass", "warn", "fail"

# Credentials every working staff member must hold. Matches the list used by
# the staff credential alerts (PR 65); easy to extend per state rules.
REQUIRED_CREDENTIALS = ("Background Check", "CPR", "First Aid")
STAFF_ROLES = ("admin", "staff")
EXPIRING_DAYS = 30
ATTENDANCE_DAYS = 30
INCIDENT_DAYS = 365
_MAX_ITEMS = 50


def _check(key, label, status, detail, items=None):
    items = items or []
    return {"key": key, "label": label, "status": status, "detail": detail,
            "count": len(items) if status != PASS else 0, "items": items[:_MAX_ITEMS]}


def _ok_or(items, key, label, ok_detail, bad_detail, bad_status=FAIL):
    if items:
        return _check(key, label, bad_status, bad_detail.format(n=len(items)), items)
    return _check(key, label, PASS, ok_detail)


def _name(first, last):
    return f"{first} {last}".strip()


def _children_section(db: Session, today: date):
    children = db.query(Child).filter(Child.is_active == True).order_by(Child.last_name, Child.first_name).all()  # noqa: E712
    ids = [c.id for c in children]
    forms = {f.child_id: f for f in db.query(EnrollmentForm).filter(EnrollmentForm.child_id.in_(ids)).all()} if ids else {}
    imms: dict = {}
    if ids:
        for r in db.query(ImmunizationRecord).filter(ImmunizationRecord.child_id.in_(ids)).all():
            imms.setdefault(r.child_id, []).append(r)

    missing_form = []
    for c in children:
        f = forms.get(c.id)
        if f is None:
            missing_form.append({"child": _name(c.first_name, c.last_name), "child_id": str(c.id), "reason": "No enrollment form"})
        elif not f.is_complete:
            missing_form.append({"child": _name(c.first_name, c.last_name), "child_id": str(c.id), "reason": "Form incomplete"})
        elif not f.parent_signed_at:
            missing_form.append({"child": _name(c.first_name, c.last_name), "child_id": str(c.id), "reason": "Parent signature missing"})

    no_imm, expired_imm = [], []
    for c in children:
        records = imms.get(c.id, [])
        if not records:
            no_imm.append({"child": _name(c.first_name, c.last_name), "child_id": str(c.id)})
            continue
        for r in records:
            if r.expiration_date and r.expiration_date < today:
                expired_imm.append({"child": _name(c.first_name, c.last_name), "child_id": str(c.id),
                                    "record": r.vaccine_name, "expired_on": r.expiration_date.isoformat()})

    return {
        "key": "children", "title": "Children's files", "summary": f"{len(children)} enrolled",
        "checks": [
            _ok_or(missing_form, "enrollment_forms", "Enrollment forms",
                   "Every enrolled child has a complete, signed enrollment form.",
                   "{n} child(ren) are missing a complete, signed enrollment form."),
            _ok_or(no_imm, "immunizations_on_file", "Immunization records on file",
                   "Every enrolled child has immunization records on file.",
                   "{n} child(ren) have no immunization records."),
            _ok_or(expired_imm, "immunizations_current", "Immunizations current",
                   "No immunization records are expired.",
                   "{n} immunization record(s) are expired."),
        ],
    }


def _staff_section(db: Session, today: date):
    staff = (db.query(User).filter(User.role.in_(STAFF_ROLES), User.is_active == True)  # noqa: E712
             .order_by(User.last_name, User.first_name).all())
    ids = [u.id for u in staff]
    newest: dict = {}
    if ids:
        for c in db.query(StaffCredential).filter(StaffCredential.user_id.in_(ids)).all():
            key = (c.user_id, c.credential_type.strip().lower())
            cur = newest.get(key)
            rank = (c.expiration_date or date.max, c.issue_date or date.min)
            if cur is None or rank > (cur.expiration_date or date.max, cur.issue_date or date.min):
                newest[key] = c

    missing, expired, expiring = [], [], []
    soon = today + timedelta(days=EXPIRING_DAYS)
    for u in staff:
        who = _name(u.first_name, u.last_name)
        for req in REQUIRED_CREDENTIALS:
            c = newest.get((u.id, req.lower()))
            if c is None:
                missing.append({"staff": who, "credential": req})
            elif c.expiration_date and c.expiration_date < today:
                expired.append({"staff": who, "credential": req, "expired_on": c.expiration_date.isoformat()})
            elif c.expiration_date and c.expiration_date <= soon:
                expiring.append({"staff": who, "credential": req, "expires_on": c.expiration_date.isoformat()})

    return {
        "key": "staff", "title": "Staff files", "summary": f"{len(staff)} active staff",
        "checks": [
            _ok_or(missing, "credentials_on_file", "Required credentials on file",
                   f"Every staff member has {', '.join(REQUIRED_CREDENTIALS)} on file.",
                   "{n} required credential(s) are missing."),
            _ok_or(expired, "credentials_current", "Credentials current",
                   "No required credentials are expired.", "{n} required credential(s) are expired."),
            _ok_or(expiring, "credentials_expiring", f"Expiring within {EXPIRING_DAYS} days",
                   f"Nothing expires in the next {EXPIRING_DAYS} days.",
                   "{n} credential(s) expire soon. Renew before the visit.", bad_status=WARN),
        ],
    }


def _attendance_section(db: Session, today: date):
    since = today - timedelta(days=ATTENDANCE_DAYS)
    rows = (db.query(Attendance, Child.first_name, Child.last_name)
            .join(Child, Child.id == Attendance.child_id)
            .filter(Attendance.attendance_date >= since, Attendance.attendance_date <= today,
                    Attendance.check_out_time.is_(None))
            .order_by(Attendance.attendance_date).all())
    total = db.query(Attendance).filter(Attendance.attendance_date >= since, Attendance.attendance_date <= today).count()
    items = [{"date": a.attendance_date.isoformat(), "child": _name(f, l)} for a, f, l in rows]
    return {
        "key": "attendance", "title": "Sign-in and sign-out", "summary": f"{total} check-ins in the last {ATTENDANCE_DAYS} days",
        "checks": [_ok_or(items, "sign_out", "Sign-out recorded",
                          "Every check-in has a sign-out time.",
                          "{n} check-in(s) have no sign-out time.")],
    }


def _incidents_section(db: Session, today: date):
    since = today - timedelta(days=INCIDENT_DAYS)
    rows = (db.query(IncidentReport, Child.first_name, Child.last_name)
            .join(Child, Child.id == IncidentReport.child_id)
            .filter(IncidentReport.incident_date >= since)
            .order_by(IncidentReport.incident_date).all())

    def item(r, f, l):
        return {"date": r.incident_date.isoformat(), "child": _name(f, l), "type": r.incident_type, "report_id": str(r.id)}

    parent = [item(r, f, l) for r, f, l in rows if not r.parent_notified]
    dcfs = [item(r, f, l) for r, f, l in rows if r.dcfs_notification_required and not r.dcfs_notified_at]
    unsigned = [item(r, f, l) for r, f, l in rows if not r.staff_signed_at]
    return {
        "key": "incidents", "title": "Incident reports", "summary": f"{len(rows)} in the last 12 months",
        "checks": [
            _ok_or(parent, "parent_notified", "Parents notified",
                   "Parents were notified of every incident.", "{n} incident(s) have no parent notification recorded."),
            _ok_or(dcfs, "dcfs_notified", "DCFS notified where required",
                   "Every incident that required DCFS notification was reported.",
                   "{n} incident(s) need DCFS notification recorded."),
            _ok_or(unsigned, "staff_signed", "Staff signature",
                   "Every incident report is signed.", "{n} incident report(s) are not signed.", bad_status=WARN),
        ],
    }


def _medications_section(db: Session, today: date):
    rows = (db.query(MedicationAuthorization, Child.first_name, Child.last_name)
            .join(Child, Child.id == MedicationAuthorization.child_id)
            .filter(MedicationAuthorization.is_active == True).all())  # noqa: E712
    unsigned = [{"child": _name(f, l), "medication": m.medication_name} for m, f, l in rows if not m.parent_signed_at]
    past_end = [{"child": _name(f, l), "medication": m.medication_name, "ended_on": m.end_date.isoformat()}
                for m, f, l in rows if m.end_date and m.end_date < today]
    return {
        "key": "medications", "title": "Medication authorizations", "summary": f"{len(rows)} active",
        "checks": [
            _ok_or(unsigned, "parent_signed", "Parent authorization signed",
                   "Every active medication has a signed parent authorization.",
                   "{n} active medication(s) have no parent signature."),
            _ok_or(past_end, "not_past_end", "Authorizations current",
                   "No active authorization is past its end date.",
                   "{n} authorization(s) are past their end date but still active.", bad_status=WARN),
        ],
    }


def _alerts_section(db: Session, today: date):
    # Record-access alerts are for the director's eyes, not a visit report that
    # any staff member can open and hand over.
    rows = (db.query(ComplianceAlert)
            .filter(ComplianceAlert.alert_type.notin_(ACCESS_ALERT_TYPES))
            .filter(ComplianceAlert.is_resolved == False, ComplianceAlert.severity.in_(("high", "critical")))  # noqa: E712
            .order_by(ComplianceAlert.due_date).all())
    items = [{"reason": a.description, "severity": a.severity,
              "due": a.due_date.isoformat() if a.due_date else ""} for a in rows]
    return {
        "key": "alerts", "title": "Open compliance alerts", "summary": f"{len(items)} high or critical",
        "checks": [_ok_or(items, "open_alerts", "High and critical alerts resolved",
                          "No open high or critical compliance alerts.",
                          "{n} high or critical alert(s) are still open.")],
    }


def licensing_report(db: Session, today: date | None = None) -> dict:
    today = today or date.today()
    sections = [
        _children_section(db, today),
        _staff_section(db, today),
        _attendance_section(db, today),
        _incidents_section(db, today),
        _medications_section(db, today),
        _alerts_section(db, today),
    ]
    for s in sections:
        statuses = {c["status"] for c in s["checks"]}
        s["status"] = FAIL if FAIL in statuses else WARN if WARN in statuses else PASS
    checks = [c for s in sections for c in s["checks"]]
    failing = sum(c["status"] == FAIL for c in checks)
    return {
        "generated_on": today.isoformat(),
        "ready": failing == 0,
        "failing": failing,
        "warnings": sum(c["status"] == WARN for c in checks),
        "sections": sections,
    }
