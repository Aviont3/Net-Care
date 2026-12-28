# CACFP Monthly Claim Endpoint Tests
# ============================================

from datetime import date, datetime

from app.core.config import settings
from app.models.cacfp import CACFPEligibility
from app.models.daily_operations import Activity
from app.services.cacfp_rates import CASH_IN_LIEU, RATES

BASE = f"{settings.API_V1_PREFIX}/cacfp"


def _seed(db, child, user, tier="free", lunches=2):
    db.add(CACFPEligibility(
        child_id=child.id,
        eligibility_tier=tier,
        determination_date=date(2026, 7, 1),
        expiration_date=date(2027, 6, 30),
        determination_method="household_application",
        is_active=True,
    ))
    for day in range(1, lunches + 1):
        db.add(Activity(
            child_id=child.id,
            activity_date=date(2026, 11, day),
            activity_time=datetime(2026, 11, day, 12, 0),
            activity_type="meal",
            meal_type="lunch",
            cacfp_compliant=True,
            activity_name="Lunch",
            logged_by=user.id,
        ))
    db.commit()


class TestClaimCalculation:
    def test_calculate_uses_current_rates(self, client, db, admin_headers, test_admin, test_child):
        _seed(db, test_child, test_admin, tier="free", lunches=2)
        r = client.get(f"{BASE}/claims/calculate", params={"year": 2026, "month": 11}, headers=admin_headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["lunch_count"] == 2
        assert body["free_enrolled"] == 1
        expected = round(2 * (RATES["lunch"]["free"] + CASH_IN_LIEU), 2)
        assert body["total_reimbursement"] == expected

    def test_calculate_empty_month(self, client, admin_headers):
        r = client.get(f"{BASE}/claims/calculate", params={"year": 2026, "month": 1}, headers=admin_headers)
        assert r.status_code == 200
        assert r.json()["total_reimbursement"] == 0


class TestClaimRoutes:
    def test_reconciliation_route_is_not_shadowed(self, client, admin_headers):
        """/claims/reconciliation must not be captured by /claims/{claim_id}."""
        r = client.get(f"{BASE}/claims/reconciliation", params={"year": 2026, "month": 11}, headers=admin_headers)
        assert r.status_code == 200, r.text
        assert "all_valid" in r.json()

    def test_save_submit_and_export(self, client, db, admin_headers, test_admin, test_child):
        _seed(db, test_child, test_admin)
        calc = client.get(f"{BASE}/claims/calculate", params={"year": 2026, "month": 11}, headers=admin_headers).json()
        calc.pop("breakdown")
        saved = client.post(f"{BASE}/claims/", json=calc, headers=admin_headers)
        assert saved.status_code == 201, saved.text
        claim_id = saved.json()["id"]

        submitted = client.patch(f"{BASE}/claims/{claim_id}/submit", headers=admin_headers)
        assert submitted.status_code == 200
        assert submitted.json()["status"] == "submitted"

        again = client.patch(f"{BASE}/claims/{claim_id}/submit", headers=admin_headers)
        assert again.status_code == 409

        csv = client.get(f"{BASE}/claims/export/csv", params={"year": 2026, "month": 11}, headers=admin_headers)
        assert csv.status_code == 200
        assert csv.text.splitlines()[0].startswith("Site Name,Claim Month")

    def test_saved_draft_and_csv_match_calculate_operating_days(self, client, db, admin_headers, test_admin, test_child):
        from datetime import time
        from app.models.daily_operations import Attendance

        _seed(db, test_child, test_admin, lunches=1)
        db.add(Attendance(child_id=test_child.id, attendance_date=date(2026, 11, 1), check_in_time=time(8, 0),
                          check_in_by_name="Parent", recorded_by=test_admin.id))
        db.commit()

        calc = client.get(f"{BASE}/claims/calculate", params={"year": 2026, "month": 11}, headers=admin_headers).json()
        assert calc["operating_days"] == 1
        assert calc["total_attendance"] == 1

        stale = {k: calc[k] for k in calc if k != "breakdown"}
        stale["operating_days"] = 0
        saved = client.post(f"{BASE}/claims/", json=stale, headers=admin_headers)
        assert saved.status_code == 201, saved.text
        assert saved.json()["operating_days"] == calc["operating_days"]
        assert saved.json()["total_attendance"] == calc["total_attendance"]

        listed = client.get(f"{BASE}/claims/", params={"year": 2026}, headers=admin_headers).json()
        draft = next(c for c in listed if c["claim_month"] == 11)
        assert draft["operating_days"] == 1
        assert draft["total_attendance"] == 1

        csv = client.get(f"{BASE}/claims/export/csv", params={"year": 2026, "month": 11}, headers=admin_headers)
        assert csv.status_code == 200
        import csv as csv_mod
        import io
        exported = next(csv_mod.DictReader(io.StringIO(csv.text)))
        assert exported["Operating Days"] == "1"
        assert exported["Total Attendance"] == "1"


class TestReconciliation:
    def test_breakfast_and_lunch_for_one_present_child_is_valid(self, client, db, admin_headers, test_admin, test_child):
        from datetime import time
        from app.models.daily_operations import Attendance
        day = date(2026, 11, 3)
        db.add(Attendance(child_id=test_child.id, attendance_date=day, check_in_time=time(8, 0),
                          check_in_by_name="Parent", recorded_by=test_admin.id))
        for meal, hour in (("breakfast", 8), ("lunch", 12)):
            db.add(Activity(child_id=test_child.id, activity_date=day, activity_time=datetime(2026, 11, 3, hour),
                            activity_type="meal", meal_type=meal, cacfp_compliant=True,
                            activity_name=meal.title(), logged_by=test_admin.id))
        db.commit()
        r = client.get(f"{BASE}/claims/reconciliation", params={"year": 2026, "month": 11}, headers=admin_headers)
        assert r.status_code == 200
        body = r.json()
        assert body["days_checked"] == 1
        assert body["results"][0]["meal_count"] == 1
        assert body["all_valid"] is True

    def test_more_lunches_than_children_present_is_flagged(self, client, db, admin_headers, test_admin, test_child):
        _seed(db, test_child, test_admin, lunches=1)  # lunch on Nov 1, nobody checked in
        r = client.get(f"{BASE}/claims/reconciliation", params={"year": 2026, "month": 11}, headers=admin_headers)
        assert r.json()["all_valid"] is False
