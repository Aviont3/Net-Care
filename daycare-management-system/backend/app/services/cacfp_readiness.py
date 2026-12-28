"""
CACFP Claim Readiness Checklist
================================
Answers one question for a director: "Is this month's food claim ready to
file?" Each check returns pass, warn or fail with the records to fix, so the
claim can go to the state without a sponsor or reviewer finding problems first.

Checks:
  1. Meals recorded        - every day children attended has meals logged;
                             a finished month with no activity is not ready
  2. Meal type set         - every meal says breakfast/lunch/supper/snack
  3. Meal pattern          - no meals failing the USDA component check
  4. Eligibility on file   - every child who attended has an active eligibility
  5. Eligibility current   - no active eligibility expired before month end
  6. Meals vs attendance   - no meal service exceeds children present (all days)
  7. Claim saved           - a claim for the month is saved or submitted

Read-only: nothing is written to the database.
"""
import calendar
import uuid
from datetime import date

from sqlalchemy import extract, func
from sqlalchemy.orm import Session

from app.models.cacfp import CACFPEligibility, CACFPMonthlyClaim
from app.models.child import Child
from app.models.daily_operations import Activity, Attendance
from app.services.cacfp_claims import calculate_monthly_claim

PASS, WARN, FAIL = "pass", "warn", "fail"

# Cap the number of example items returned per check, so a bad month does not
# produce a huge payload. The count is always exact.
_MAX_ITEMS = 25


def _month_filter(column, year: int, month: int):
    return (extract("year", column) == year, extract("month", column) == month)


def _as_date(value) -> date:
    """SQLite returns ISO strings for distinct() on dates; Postgres returns date."""
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _as_uuid(value) -> uuid.UUID:
    """SQLite returns strings for distinct() on UUID columns; Postgres returns UUID."""
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def _check(key: str, label: str, status: str, detail: str, items=None, count: int = 0) -> dict:
    items = items or []
    return {
        "key": key,
        "label": label,
        "status": status,
        "detail": detail,
        "count": count,
        "items": items[:_MAX_ITEMS],
    }


def _child_names(db: Session, child_ids) -> dict:
    if not child_ids:
        return {}
    rows = db.query(Child.id, Child.first_name, Child.last_name).filter(Child.id.in_(list(child_ids))).all()
    return {row.id: f"{row.first_name} {row.last_name}" for row in rows}


def claim_readiness(db: Session, year: int, month: int, today: date | None = None) -> dict:
    today = today or date.today()
    month_end = date(year, month, calendar.monthrange(year, month)[1])
    in_progress = today <= month_end and (today.year, today.month) == (year, month)

    checks = []

    meal_q = db.query(Activity).filter(Activity.activity_type == "meal", *_month_filter(Activity.activity_date, year, month))

    # ── 1. Meals recorded on every attendance day ─────────────────────────
    attendance_days = {
        _as_date(r[0])
        for r in db.query(func.distinct(Attendance.attendance_date))
        .filter(*_month_filter(Attendance.attendance_date, year, month))
        .all()
    }
    meal_days = {
        _as_date(r[0])
        for r in db.query(func.distinct(Activity.activity_date))
        .filter(Activity.activity_type == "meal", *_month_filter(Activity.activity_date, year, month))
        .all()
    }
    missing_days = sorted(attendance_days - meal_days)
    if not attendance_days and not meal_days:
        if in_progress:
            checks.append(_check("meals_recorded", "Meals recorded", WARN,
                                 "No attendance or meals recorded for this month yet."))
        else:
            checks.append(_check("meals_recorded", "Meals recorded", FAIL,
                                 "No claimable activity this month: 0 operating days and 0 meals."))
    elif missing_days:
        checks.append(_check(
            "meals_recorded", "Meals recorded", FAIL,
            f"{len(missing_days)} day(s) had children present but no meals logged.",
            items=[{"date": d.isoformat()} for d in missing_days], count=len(missing_days),
        ))
    else:
        checks.append(_check("meals_recorded", "Meals recorded", PASS,
                             f"Meals logged on all {len(meal_days)} operating day(s)."))

    # ── 2. Meal type set ──────────────────────────────────────────────────
    untyped = meal_q.filter(Activity.meal_type.is_(None)).order_by(Activity.activity_date).all()
    if untyped:
        names = _child_names(db, {a.child_id for a in untyped})
        checks.append(_check(
            "meal_type_set", "Meal type set", FAIL,
            f"{len(untyped)} meal(s) have no breakfast/lunch/supper/snack type and will not be claimed.",
            items=[{"date": _as_date(a.activity_date).isoformat(), "child": names.get(a.child_id, ""),
                    "activity_id": str(a.id)} for a in untyped],
            count=len(untyped),
        ))
    else:
        checks.append(_check("meal_type_set", "Meal type set", PASS, "Every meal has a meal type."))

    # ── 3. USDA meal pattern ──────────────────────────────────────────────
    noncompliant = (
        meal_q.filter(Activity.meal_type.isnot(None), Activity.cacfp_compliant.isnot(True))
        .order_by(Activity.activity_date)
        .all()
    )
    if noncompliant:
        names = _child_names(db, {a.child_id for a in noncompliant})
        checks.append(_check(
            "meal_pattern", "USDA meal pattern", FAIL,
            f"{len(noncompliant)} meal(s) are missing a required food component or were never validated. "
            "They are excluded from the claim until corrected.",
            items=[{"date": _as_date(a.activity_date).isoformat(), "child": names.get(a.child_id, ""),
                    "meal_type": a.meal_type, "reason": a.compliance_notes or "Not validated",
                    "activity_id": str(a.id)} for a in noncompliant],
            count=len(noncompliant),
        ))
    else:
        checks.append(_check("meal_pattern", "USDA meal pattern", PASS,
                             "Every typed meal meets the USDA meal pattern."))

    # ── 4 & 5. Eligibility on file and current ────────────────────────────
    attending_ids = {
        _as_uuid(r[0]) for r in db.query(func.distinct(Attendance.child_id))
        .filter(*_month_filter(Attendance.attendance_date, year, month)).all()
    } | {
        _as_uuid(r[0]) for r in db.query(func.distinct(Activity.child_id))
        .filter(Activity.activity_type == "meal", *_month_filter(Activity.activity_date, year, month)).all()
    }
    active = (
        db.query(CACFPEligibility)
        .filter(CACFPEligibility.is_active == True)  # noqa: E712
        .all()
    )
    active_by_child = {e.child_id: e for e in active}
    names = _child_names(db, attending_ids)

    missing = sorted((cid for cid in attending_ids if cid not in active_by_child), key=lambda c: names.get(c, ""))
    if missing:
        checks.append(_check(
            "eligibility_on_file", "Eligibility on file", FAIL,
            f"{len(missing)} child(ren) attended without an active CACFP eligibility record.",
            items=[{"child": names.get(c, ""), "child_id": str(c)} for c in missing], count=len(missing),
        ))
    else:
        checks.append(_check("eligibility_on_file", "Eligibility on file", PASS,
                             f"All {len(attending_ids)} attending child(ren) have eligibility on file."))

    expired = sorted(
        (e for cid, e in active_by_child.items() if cid in attending_ids and e.expiration_date < month_end),
        key=lambda e: e.expiration_date,
    )
    if expired:
        checks.append(_check(
            "eligibility_current", "Eligibility current", FAIL,
            f"{len(expired)} eligibility record(s) expire before the end of the month. Renew them before filing.",
            items=[{"child": names.get(e.child_id, ""), "child_id": str(e.child_id),
                    "expired_on": e.expiration_date.isoformat()} for e in expired],
            count=len(expired),
        ))
    else:
        checks.append(_check("eligibility_current", "Eligibility current", PASS,
                             "No eligibility records expire this month."))

    # ── 6. Meals vs attendance, every day ─────────────────────────────────
    per_day_meal = (
        db.query(Activity.activity_date, Activity.meal_type, func.count(Activity.id))
        .filter(Activity.activity_type == "meal", Activity.meal_type.isnot(None),
                *_month_filter(Activity.activity_date, year, month))
        .group_by(Activity.activity_date, Activity.meal_type)
        .all()
    )
    per_day_att = dict(
        (_as_date(d), n) for d, n in
        db.query(Attendance.attendance_date, func.count(Attendance.id))
        .filter(*_month_filter(Attendance.attendance_date, year, month))
        .group_by(Attendance.attendance_date)
        .all()
    )
    over = []
    for day, meal_type, count in per_day_meal:
        present = per_day_att.get(_as_date(day), 0)
        if count > present:
            over.append({"date": _as_date(day).isoformat(), "meal_type": meal_type,
                         "meal_count": count, "attendance_count": present})
    over.sort(key=lambda r: (r["date"], r["meal_type"]))
    if over:
        checks.append(_check(
            "meals_vs_attendance", "Meals match attendance", FAIL,
            f"{len(over)} meal service(s) claim more meals than children checked in.",
            items=over, count=len(over),
        ))
    else:
        checks.append(_check("meals_vs_attendance", "Meals match attendance", PASS,
                             "No meal service exceeds the children present, on any day."))

    # ── 6b. No meals for children reported absent, none on closed days (#39) ──
    from app.services.family_comms import absent_children_by_day, closed_dates
    month_start = date(year, month, 1)
    absent_by_day = absent_children_by_day(db, month_start, month_end)
    closed = closed_dates(db, month_start, month_end)
    present_pairs = {
        (_as_uuid(cid), _as_date(d)) for cid, d in
        db.query(Attendance.child_id, Attendance.attendance_date)
        .filter(*_month_filter(Attendance.attendance_date, year, month)).all()
    }
    flagged = []
    for cid, d in (
        db.query(Activity.child_id, Activity.activity_date)
        .filter(Activity.activity_type == "meal", *_month_filter(Activity.activity_date, year, month))
        .distinct().all()
    ):
        cid, d = _as_uuid(cid), _as_date(d)
        if d in closed:
            flagged.append((cid, d, "center closed"))
        elif cid in absent_by_day.get(d, ()) and (cid, d) not in present_pairs:
            flagged.append((cid, d, "reported absent"))
    if flagged:
        names_flagged = _child_names(db, {c for c, _, _ in flagged})
        flagged.sort(key=lambda r: (r[1], names_flagged.get(r[0], "")))
        checks.append(_check(
            "absent_meals", "No meals for absent children", FAIL,
            f"{len(flagged)} meal day(s) were logged for a child reported absent or on a closed day. "
            "Fix or remove them before claiming.",
            items=[{"date": d.isoformat(), "child": names_flagged.get(c, ""), "why": why} for c, d, why in flagged],
            count=len(flagged),
        ))
    else:
        checks.append(_check("absent_meals", "No meals for absent children", PASS,
                             "No meals were logged for children reported absent or on closed days."))

    # ── 7. Claim saved ────────────────────────────────────────────────────
    claim = (
        db.query(CACFPMonthlyClaim)
        .filter(CACFPMonthlyClaim.claim_year == year, CACFPMonthlyClaim.claim_month == month)
        .order_by(CACFPMonthlyClaim.created_at.desc())
        .first()
    )
    if claim is None:
        status = WARN
        detail = "Month still in progress." if in_progress else "No claim saved yet. Save a draft from the claims page."
        claim_status = None
    elif claim.status == "draft":
        status, detail, claim_status = WARN, "Draft saved, not yet submitted.", "draft"
    else:
        status, detail, claim_status = PASS, f"Claim {claim.status}.", claim.status
    checks.append(_check("claim_saved", "Claim saved", status, detail))

    calc = calculate_monthly_claim(db, year, month)
    claimable_meals = calc["breakfast_count"] + calc["lunch_count"] + calc["supper_count"] + calc["snack_count"]
    failing = sum(1 for c in checks if c["status"] == FAIL)
    warnings = sum(1 for c in checks if c["status"] == WARN)

    return {
        "claim_year": year,
        "claim_month": month,
        "month_in_progress": in_progress,
        "ready": failing == 0 and not in_progress,
        "failing": failing,
        "warnings": warnings,
        "claim_status": claim_status,
        "estimated_reimbursement": calc["total_reimbursement"],
        "claimable_meals": claimable_meals,
        "checks": checks,
    }
