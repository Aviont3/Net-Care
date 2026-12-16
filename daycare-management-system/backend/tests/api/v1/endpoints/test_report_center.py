# Reports hub tests
# ============================================

import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from app.core.config import settings
from app.core.security import create_access_token
from app.models.billing import Invoice, Payment
from app.models.child import Child
from app.models.daily_operations import Activity, Attendance
from app.models.enrollment_crm import AgeGroup, Lead, LeadChild
from app.models.health_safety import IncidentReport, MedicationAuthorization, MedicationLog
from app.models.user import User
from app.services.reports_hub import billing_report, build_report

URL = f"{settings.API_V1_PREFIX}/report-center"
START, END = date(2026, 12, 1), date(2026, 12, 15)


def _summary(report):
    return {s["label"]: s["value"] for s in report["summary"]}


def _table(report, key):
    return next(t for t in report["tables"] if t["key"] == key)["rows"]


def _attend(db, child, admin, day, cin=time(8), cout=time(16), late=False):
    db.add(Attendance(child_id=child.id, attendance_date=day, check_in_time=cin, check_out_time=cout,
                      check_in_by_name="Parent", recorded_by=admin.id, is_late_pickup=late))


def test_list_hides_billing_from_staff(client, auth_headers, admin_headers):
    staff = {r["key"] for r in client.get(f"{URL}/", headers=auth_headers).json()}
    admin = {r["key"] for r in client.get(f"{URL}/", headers=admin_headers).json()}
    assert "billing" not in staff and "attendance" in staff
    assert "billing" in admin


def test_billing_is_admin_only(client, auth_headers, admin_headers):
    assert client.get(f"{URL}/billing", headers=auth_headers).status_code == 403
    assert client.get(f"{URL}/billing", headers=admin_headers).status_code == 200


def test_parent_gets_403(client, db):
    parent = User(email="p@example.com", password_hash="x", first_name="P", last_name="Q", role="parent", is_active=True)
    db.add(parent)
    db.commit()
    headers = {"Authorization": f"Bearer {create_access_token({'sub': parent.email})}"}
    assert client.get(f"{URL}/attendance", headers=headers).status_code == 403


def test_unknown_report_and_bad_range(client, auth_headers):
    assert client.get(f"{URL}/nope", headers=auth_headers).status_code == 404
    r = client.get(f"{URL}/attendance", params={"start": "2026-12-10", "end": "2026-12-01"}, headers=auth_headers)
    assert r.status_code == 400
    r = client.get(f"{URL}/attendance", params={"start": "2024-01-01", "end": "2026-12-01"}, headers=auth_headers)
    assert r.status_code == 400


def test_attendance_counts_days_and_hours(db, test_admin, test_child):
    other = Child(first_name="Zed", last_name="Young", date_of_birth=date(2022, 1, 1),
                  enrollment_date=date(2024, 1, 1), is_active=True)
    db.add(other)
    db.commit()
    _attend(db, test_child, test_admin, date(2026, 12, 2))                       # 8h
    _attend(db, test_child, test_admin, date(2026, 12, 3), cout=time(18), late=True)  # 10h
    _attend(db, other, test_admin, date(2026, 12, 3), cout=None)                  # no sign-out
    _attend(db, test_child, test_admin, date(2026, 11, 30))                      # outside range
    db.commit()

    report = build_report(db, "attendance", START, END)
    s = _summary(report)
    assert s["Days open"] == 2
    assert s["Children attended"] == 2
    assert s["Average children per day"] == 1.5
    assert s["Total care hours"] == 18.0
    assert s["Late pickups"] == 1
    assert s["Missing sign-outs"] == 1
    emma = next(r for r in _table(report, "by_child") if r["child"] == "Emma Johnson")
    assert emma == {"child": "Emma Johnson", "days_present": 2, "total_hours": 18.0, "avg_hours": 9.0,
                    "late_pickups": 1, "missing_sign_out": 0}
    assert [r["date"] for r in _table(report, "by_day")] == ["2026-12-02", "2026-12-03"]


def test_attendance_csv_export(client, db, auth_headers, test_admin, test_child):
    _attend(db, test_child, test_admin, date(2026, 12, 2))
    db.commit()
    r = client.get(f"{URL}/attendance", params={"start": START.isoformat(), "end": END.isoformat(),
                                                "format": "csv", "table": "by_day"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attendance_by_day_2026-12-01_2026-12-15.csv" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0] == ["Date", "Children present", "Total hours", "Late pickups"]
    assert rows[1] == ["2026-12-02", "1", "8.0", "0"]
    bad = client.get(f"{URL}/attendance", params={"format": "csv", "table": "nope"}, headers=auth_headers)
    assert bad.status_code == 400


def test_enrollment_capacity_and_pipeline(db, test_child):
    group = AgeGroup(name="School age", min_age_months=60, max_age_months=144, licensed_capacity=10)
    db.add(group)
    db.flush()
    lead = Lead(parent_first_name="Ann", parent_last_name="Lee", stage="waitlisted", status_token="tok-1",
                stage_changed_at=datetime(2026, 12, 5), waitlist_added_at=datetime(2026, 12, 5))
    db.add(lead)
    db.flush()
    db.add(LeadChild(lead_id=lead.id, first_name="Bo", age_group_id=group.id))
    db.commit()

    report = build_report(db, "enrollment", START, END)
    s = _summary(report)
    assert s["Enrolled on end date"] == 1
    assert s["On waitlist now"] == 1
    pre = next(r for r in _table(report, "capacity") if r["age_group"] == "School age")
    assert pre["enrolled"] == 1 and pre["waitlisted"] == 1 and pre["open_spots"] == 9
    waitlisted = next(r for r in _table(report, "pipeline") if r["stage"] == "Waitlisted")
    assert waitlisted["families_now"] == 1


def test_meals_pattern_counts(db, test_admin, test_child):
    def meal(kind, ok, day=date(2026, 12, 4)):
        db.add(Activity(child_id=test_child.id, activity_date=day, activity_time=datetime.combine(day, time(9)),
                        activity_type="meal", meal_type=kind, activity_name=kind, cacfp_compliant=ok,
                        logged_by=test_admin.id))
    meal("breakfast", True)
    meal("lunch", False)
    meal("snack", None)
    meal("lunch", True, day=date(2026, 11, 1))  # outside range
    db.commit()

    report = build_report(db, "meals", START, END)
    s = _summary(report)
    assert s["Meals and snacks logged"] == 3
    assert s["Meet USDA pattern"] == 1 and s["Miss USDA pattern"] == 1
    lunch = next(r for r in _table(report, "by_meal") if r["meal"] == "Lunch")
    assert lunch == {"meal": "Lunch", "served": 1, "meets_pattern": 0, "misses_pattern": 1, "not_checked": 0}
    assert _table(report, "by_child")[0]["total"] == 3


def test_health_safety(db, test_admin, test_child):
    db.add(IncidentReport(child_id=test_child.id, incident_date=date(2026, 12, 3), incident_time=time(10),
                          incident_type="injury", description="Fell", circumstances="Yard", action_taken="Ice",
                          parent_notified=False, dcfs_notification_required=True, reported_by=test_admin.id))
    auth = MedicationAuthorization(child_id=test_child.id, medication_name="Inhaler", dosage="2 puffs",
                                   frequency="as needed", administration_instructions="Asthma",
                                   start_date=date(2026, 1, 1), is_active=True)
    db.add(auth)
    db.flush()
    for d in (2, 9):
        db.add(MedicationLog(child_id=test_child.id, authorization_id=auth.id, administration_date=date(2026, 12, d),
                             administration_time=time(12), dosage_given="2 puffs", administered_by=test_admin.id))
    db.commit()

    report = build_report(db, "health_safety", START, END)
    s = _summary(report)
    assert s["Incidents"] == 1 and s["Parent not notified"] == 1 and s["DCFS not yet notified"] == 1
    assert s["Medication doses given"] == 2
    assert _table(report, "medications") == [{"child": "Emma Johnson", "medication": "Inhaler", "doses_given": 2}]
    assert _table(report, "incidents")[0]["dcfs_notified"] == "No"


def test_billing_totals(db, test_parent):
    def invoice(num, period, total, status="open", due=None):
        inv = Invoice(parent_id=test_parent.id, invoice_number=num, period_start=period, period_end=period,
                      issue_date=period, due_date=due or period + timedelta(days=7), status=status,
                      subtotal=Decimal(total), total=Decimal(total), amount_paid=Decimal("0"))
        db.add(inv)
        db.flush()
        return inv

    dec = invoice("INV-1", date(2026, 12, 1), "500.00")
    invoice("INV-0", date(2026, 11, 1), "500.00", due=date(2026, 11, 8))  # older, overdue, unpaid
    invoice("INV-V", date(2026, 12, 1), "999.00", status="void")
    db.add(Payment(invoice_id=dec.id, parent_id=test_parent.id, amount=Decimal("200.00"), method="cash",
                   status="succeeded", paid_on=date(2026, 12, 5)))
    dec.amount_paid = Decimal("200.00")
    db.commit()

    report = billing_report(db, START, END, today=END)
    s = _summary(report)
    assert s["Billed"] == "$500.00"
    assert s["Collected"] == "$200.00"
    assert s["Outstanding now"] == "$800.00"
    assert s["Overdue now"] == "$800.00" and s["Overdue invoices"] == 2
    fam = _table(report, "families")[0]
    assert fam["balance_due"] == "800.00" and fam["oldest_overdue"] == "2026-11-08"
    assert _table(report, "payment_methods") == [{"method": "cash", "count": 1, "amount": "200.00"}]
