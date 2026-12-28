# CACFP Claim Readiness Checklist Tests
# ============================================

from datetime import date, datetime, time

from app.core.config import settings
from app.models.cacfp import CACFPEligibility
from app.models.daily_operations import Activity, Attendance
from app.services.cacfp_rates import CASH_IN_LIEU, RATES
from app.services.cacfp_readiness import claim_readiness

BASE = f"{settings.API_V1_PREFIX}/cacfp"
Y, M = 2026, 11


def _eligibility(db, child, expires=date(2027, 6, 30)):
    db.add(CACFPEligibility(
        child_id=child.id, eligibility_tier="free",
        determination_date=date(2026, 7, 1), expiration_date=expires,
        determination_method="household_application", is_active=True,
    ))


def _attend(db, child, user, day):
    db.add(Attendance(
        child_id=child.id, attendance_date=date(Y, M, day), check_in_time=time(8, 0),
        check_in_by_name="Parent", recorded_by=user.id,
    ))


def _meal(db, child, user, day, meal_type="lunch", compliant=True):
    db.add(Activity(
        child_id=child.id, activity_date=date(Y, M, day), activity_time=datetime(Y, M, day, 12, 0),
        activity_type="meal", meal_type=meal_type, cacfp_compliant=compliant,
        activity_name="Meal", logged_by=user.id,
    ))


def _by_key(result):
    return {c["key"]: c for c in result["checks"]}


def test_clean_month_passes_with_estimate(client, db, admin_headers, test_admin, test_child):
    _eligibility(db, test_child)
    for d in (2, 3):
        _attend(db, test_child, test_admin, d)
        _meal(db, test_child, test_admin, d)
    db.commit()

    r = client.get(f"{BASE}/claims/readiness", params={"year": Y, "month": M}, headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    checks = _by_key(body)
    for key in ("meals_recorded", "meal_type_set", "meal_pattern", "eligibility_on_file",
                "eligibility_current", "meals_vs_attendance"):
        assert checks[key]["status"] == "pass", checks[key]
    assert checks["claim_saved"]["status"] == "warn"
    assert body["failing"] == 0
    assert body["ready"] is True
    assert body["claimable_meals"] == 2
    assert body["estimated_reimbursement"] == round(2 * (RATES["lunch"]["free"] + CASH_IN_LIEU), 2)


def test_problems_are_flagged(db, test_admin, test_child):
    # Attended on the 2nd and 3rd, meal only on the 2nd -> missing day
    _attend(db, test_child, test_admin, 2)
    _attend(db, test_child, test_admin, 3)
    # Two lunches on the 2nd for one child present -> over attendance
    _meal(db, test_child, test_admin, 2)
    _meal(db, test_child, test_admin, 2, compliant=False)
    _meal(db, test_child, test_admin, 2, meal_type=None)
    db.commit()  # no eligibility on file

    result = claim_readiness(db, Y, M, today=date(2026, 12, 14))
    checks = _by_key(result)
    assert checks["meals_recorded"]["status"] == "fail"
    assert checks["meals_recorded"]["items"] == [{"date": "2026-11-03"}]
    assert checks["meal_type_set"]["count"] == 1
    assert checks["meal_pattern"]["count"] == 1
    assert checks["eligibility_on_file"]["status"] == "fail"
    assert checks["meals_vs_attendance"]["items"][0]["meal_count"] == 2
    assert result["ready"] is False
    assert result["failing"] >= 5


def test_expired_eligibility_fails(db, test_admin, test_child):
    _eligibility(db, test_child, expires=date(2026, 11, 15))
    _attend(db, test_child, test_admin, 2)
    _meal(db, test_child, test_admin, 2)
    db.commit()
    checks = _by_key(claim_readiness(db, Y, M, today=date(2026, 12, 14)))
    assert checks["eligibility_current"]["status"] == "fail"
    assert checks["eligibility_current"]["items"][0]["expired_on"] == "2026-11-15"


def test_month_in_progress_is_not_ready(db, test_admin, test_child):
    result = claim_readiness(db, Y, M, today=date(2026, 11, 20))
    assert result["month_in_progress"] is True
    assert result["ready"] is False


def test_empty_past_month_is_not_ready(client, db, admin_headers):
    result = claim_readiness(db, Y, M, today=date(2026, 12, 14))
    checks = _by_key(result)
    assert result["month_in_progress"] is False
    assert result["claimable_meals"] == 0
    assert result["ready"] is False
    assert result["failing"] >= 1
    assert checks["meals_recorded"]["status"] == "fail"
    assert "0 operating days" in checks["meals_recorded"]["detail"]
    assert "0 meals" in checks["meals_recorded"]["detail"]

    r = client.get(f"{BASE}/claims/readiness", params={"year": Y, "month": M}, headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ready"] is False
    assert body["month_in_progress"] is False


def test_readiness_requires_staff(client, db):
    r = client.get(f"{BASE}/claims/readiness", params={"year": Y, "month": M})
    assert r.status_code in (401, 403)
