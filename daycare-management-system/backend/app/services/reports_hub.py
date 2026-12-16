"""
Reports hub
===========
Read-only reports for the staff Reports page. Every report takes a date range
and returns the same shape, so the page can draw any of them and export any
table as CSV:

    {
      "key", "title", "start", "end",
      "summary": [{"label", "value"}],
      "tables":  [{"key", "title", "columns": [{"key", "label"}], "rows": [{...}]}],
    }

Reports:
  attendance      - days and hours per child, children present per day
  enrollment      - enrolled/withdrawn children, capacity per age group, pipeline
  meals           - meals logged by type and by child, CACFP pattern check
  health_safety   - incidents by type, incident log, medication doses given
  billing         - (admin only) billed, collected, outstanding, family balances

Nothing is written.
"""
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Callable, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.billing import Invoice, Payment
from app.models.child import Child, Parent
from app.models.daily_operations import Activity, Attendance
from app.models.enrollment_crm import LEAD_STAGES, Lead, WaitlistOffer
from app.models.health_safety import IncidentReport, MedicationAuthorization, MedicationLog
from app.services import waitlist_service
from app.services.billing import balance_due, money
from app.services.lead_service import STAGE_LABELS

MAX_RANGE_DAYS = 366
MEAL_TYPES = ("breakfast", "lunch", "supper", "snack")


class ReportError(Exception):
    """Bad report request; the message is safe to show staff."""


def _cols(*pairs) -> List[Dict]:
    return [{"key": k, "label": label} for k, label in pairs]


def _table(key: str, title: str, columns: List[Dict], rows: List[Dict]) -> Dict:
    return {"key": key, "title": title, "columns": columns, "rows": rows}


def _stat(label: str, value) -> Dict:
    return {"label": label, "value": value}


def _child_names(db: Session, ids) -> Dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {c.id: f"{c.first_name} {c.last_name}".strip()
            for c in db.query(Child).filter(Child.id.in_(ids)).all()}


def _hours(check_in: Optional[time], check_out: Optional[time]) -> float:
    if not check_in or not check_out:
        return 0.0
    delta = datetime.combine(date.min, check_out) - datetime.combine(date.min, check_in)
    return max(delta.total_seconds() / 3600, 0.0)


def _money_str(value: Decimal) -> str:
    return f"{money(value):.2f}"


# ── Attendance ────────────────────────────────────────────────

def attendance_report(db: Session, start: date, end: date) -> Dict:
    records = (
        db.query(Attendance)
        .filter(Attendance.attendance_date >= start, Attendance.attendance_date <= end)
        .all()
    )
    names = _child_names(db, (r.child_id for r in records))

    per_child: Dict = defaultdict(lambda: {"days": set(), "hours": 0.0, "late": 0, "missing_out": 0})
    per_day: Dict = defaultdict(lambda: {"children": set(), "hours": 0.0, "late": 0})
    for r in records:
        hrs = _hours(r.check_in_time, r.check_out_time)
        c = per_child[r.child_id]
        c["days"].add(r.attendance_date)
        c["hours"] += hrs
        c["late"] += 1 if r.is_late_pickup else 0
        c["missing_out"] += 0 if r.check_out_time else 1
        d = per_day[r.attendance_date]
        d["children"].add(r.child_id)
        d["hours"] += hrs
        d["late"] += 1 if r.is_late_pickup else 0

    child_rows = sorted(
        (
            {
                "child": names.get(cid, "Unknown child"),
                "days_present": len(v["days"]),
                "total_hours": round(v["hours"], 1),
                "avg_hours": round(v["hours"] / len(v["days"]), 1) if v["days"] else 0,
                "late_pickups": v["late"],
                "missing_sign_out": v["missing_out"],
            }
            for cid, v in per_child.items()
        ),
        key=lambda r: r["child"].lower(),
    )
    day_rows = [
        {
            "date": d.isoformat(),
            "children_present": len(v["children"]),
            "total_hours": round(v["hours"], 1),
            "late_pickups": v["late"],
        }
        for d, v in sorted(per_day.items())
    ]
    open_days = len(per_day)
    total_hours = sum(v["hours"] for v in per_child.values())
    return {
        "summary": [
            _stat("Days open", open_days),
            _stat("Children attended", len(per_child)),
            _stat("Average children per day",
                  round(sum(len(v["children"]) for v in per_day.values()) / open_days, 1) if open_days else 0),
            _stat("Total care hours", round(total_hours, 1)),
            _stat("Late pickups", sum(v["late"] for v in per_child.values())),
            _stat("Missing sign-outs", sum(v["missing_out"] for v in per_child.values())),
        ],
        "tables": [
            _table("by_child", "By child", _cols(
                ("child", "Child"), ("days_present", "Days present"), ("total_hours", "Total hours"),
                ("avg_hours", "Avg hours/day"), ("late_pickups", "Late pickups"),
                ("missing_sign_out", "Missing sign-outs"),
            ), child_rows),
            _table("by_day", "By day", _cols(
                ("date", "Date"), ("children_present", "Children present"),
                ("total_hours", "Total hours"), ("late_pickups", "Late pickups"),
            ), day_rows),
        ],
    }


# ── Enrollment & waitlist ─────────────────────────────────────

def enrollment_report(db: Session, start: date, end: date) -> Dict:
    enrolled_on_end = db.query(Child).filter(
        Child.is_active == True,  # noqa: E712
        Child.enrollment_date <= end,
        or_(Child.withdrawal_date.is_(None), Child.withdrawal_date > end),
    ).count()
    started = db.query(Child).filter(Child.enrollment_date >= start, Child.enrollment_date <= end).count()
    withdrawn = db.query(Child).filter(
        Child.withdrawal_date.isnot(None), Child.withdrawal_date >= start, Child.withdrawal_date <= end,
    ).count()

    waitlist = waitlist_service.ranked_waitlist(db)
    group_rows = []
    for row in waitlist_service.capacity(db, end):
        bucket = waitlist.get(row.group.id)
        group_rows.append({
            "age_group": row.group.name,
            "capacity": row.group.licensed_capacity,
            "enrolled": row.enrolled,
            "held_by_offers": row.held,
            "open_spots": row.open_spots,
            "waitlisted": len(bucket.entries) if bucket else 0,
        })
    unmatched = waitlist.get(None)
    if unmatched and unmatched.entries:
        group_rows.append({"age_group": "No matching age group", "capacity": "", "enrolled": "",
                           "held_by_offers": "", "open_spots": "", "waitlisted": len(unmatched.entries)})

    range_start = datetime.combine(start, time.min)
    range_end = datetime.combine(end + timedelta(days=1), time.min)
    new_leads = db.query(Lead).filter(Lead.created_at >= range_start, Lead.created_at < range_end).all()
    new_by_stage: Dict[str, int] = defaultdict(int)
    for lead in new_leads:
        new_by_stage[lead.stage] += 1
    now_by_stage: Dict[str, int] = defaultdict(int)
    for (stage,) in db.query(Lead.stage).all():
        now_by_stage[stage] += 1
    stage_rows = [
        {"stage": STAGE_LABELS.get(s, s), "families_now": now_by_stage.get(s, 0),
         "new_in_range": new_by_stage.get(s, 0)}
        for s in LEAD_STAGES
    ]
    offers = db.query(WaitlistOffer).filter(
        WaitlistOffer.created_at >= range_start, WaitlistOffer.created_at < range_end,
    ).all()
    accepted = sum(1 for o in offers if o.status in ("accepted", "enrolled"))

    return {
        "summary": [
            _stat("Enrolled on end date", enrolled_on_end),
            _stat("New enrollments", started),
            _stat("Withdrawals", withdrawn),
            _stat("New inquiries", len(new_leads)),
            _stat("On waitlist now", sum(len(b.entries) for b in waitlist.values())),
            _stat("Offers made", len(offers)),
            _stat("Offers accepted", accepted),
        ],
        "tables": [
            _table("capacity", "Capacity by age group (on end date)", _cols(
                ("age_group", "Age group"), ("capacity", "Licensed capacity"), ("enrolled", "Enrolled"),
                ("held_by_offers", "Held by offers"), ("open_spots", "Open spots"), ("waitlisted", "Waitlisted"),
            ), group_rows),
            _table("pipeline", "Enrollment pipeline", _cols(
                ("stage", "Stage"), ("families_now", "Families now"), ("new_in_range", "New in range (current stage)"),
            ), stage_rows),
        ],
    }


# ── Meals ─────────────────────────────────────────────────────

def meals_report(db: Session, start: date, end: date) -> Dict:
    meals = (
        db.query(Activity)
        .filter(Activity.activity_type == "meal",
                Activity.activity_date >= start, Activity.activity_date <= end)
        .all()
    )
    names = _child_names(db, (m.child_id for m in meals))

    def _blank():
        return {"served": 0, "meets": 0, "fails": 0, "unchecked": 0}

    by_type: Dict[str, Dict] = {t: _blank() for t in MEAL_TYPES}
    by_child: Dict = defaultdict(lambda: {t: 0 for t in MEAL_TYPES + ("other",)})
    for m in meals:
        kind = m.meal_type if m.meal_type in MEAL_TYPES else "other"
        bucket = by_type.setdefault(kind, _blank())
        bucket["served"] += 1
        if m.cacfp_compliant is True:
            bucket["meets"] += 1
        elif m.cacfp_compliant is False:
            bucket["fails"] += 1
        else:
            bucket["unchecked"] += 1
        by_child[m.child_id][kind] += 1

    type_rows = [
        {"meal": k.title(), "served": v["served"], "meets_pattern": v["meets"],
         "misses_pattern": v["fails"], "not_checked": v["unchecked"]}
        for k, v in by_type.items()
    ]
    child_rows = sorted(
        ({"child": names.get(cid, "Unknown child"), **{t: v[t] for t in MEAL_TYPES},
          "total": sum(v.values())} for cid, v in by_child.items()),
        key=lambda r: r["child"].lower(),
    )
    total = len(meals)
    meets = sum(v["meets"] for v in by_type.values())
    return {
        "summary": [
            _stat("Meals and snacks logged", total),
            _stat("Meet USDA pattern", meets),
            _stat("Miss USDA pattern", sum(v["fails"] for v in by_type.values())),
            _stat("Pattern pass rate", f"{round(100 * meets / total)}%" if total else "—"),
        ],
        "tables": [
            _table("by_meal", "By meal", _cols(
                ("meal", "Meal"), ("served", "Served"), ("meets_pattern", "Meets pattern"),
                ("misses_pattern", "Misses pattern"), ("not_checked", "Not checked"),
            ), type_rows),
            _table("by_child", "By child", _cols(
                ("child", "Child"), ("breakfast", "Breakfast"), ("lunch", "Lunch"),
                ("supper", "Supper"), ("snack", "Snack"), ("total", "Total"),
            ), child_rows),
        ],
    }


# ── Health & safety ───────────────────────────────────────────

def health_safety_report(db: Session, start: date, end: date) -> Dict:
    incidents = (
        db.query(IncidentReport)
        .filter(IncidentReport.incident_date >= start, IncidentReport.incident_date <= end)
        .order_by(IncidentReport.incident_date, IncidentReport.incident_time)
        .all()
    )
    doses = (
        db.query(MedicationLog)
        .filter(MedicationLog.administration_date >= start, MedicationLog.administration_date <= end)
        .all()
    )
    names = _child_names(db, [i.child_id for i in incidents] + [d.child_id for d in doses])
    auth_ids = {d.authorization_id for d in doses}
    meds = {a.id: a.medication_name for a in
            db.query(MedicationAuthorization).filter(MedicationAuthorization.id.in_(auth_ids)).all()} if auth_ids else {}

    by_type: Dict[str, int] = defaultdict(int)
    for i in incidents:
        by_type[i.incident_type] += 1
    incident_rows = [
        {
            "date": i.incident_date.isoformat(),
            "child": names.get(i.child_id, "Unknown child"),
            "type": i.incident_type,
            "parent_notified": "Yes" if i.parent_notified else "No",
            "dcfs_required": "Yes" if i.dcfs_notification_required else "No",
            "dcfs_notified": ("Yes" if i.dcfs_notified_at else "No") if i.dcfs_notification_required else "",
            "staff_signed": "Yes" if i.staff_signed_at else "No",
        }
        for i in incidents
    ]
    dose_counts: Dict = defaultdict(int)
    for d in doses:
        dose_counts[(d.child_id, d.authorization_id)] += 1
    dose_rows = sorted(
        ({"child": names.get(cid, "Unknown child"), "medication": meds.get(aid, "Unknown"), "doses_given": n}
         for (cid, aid), n in dose_counts.items()),
        key=lambda r: (r["child"].lower(), r["medication"].lower()),
    )
    return {
        "summary": [
            _stat("Incidents", len(incidents)),
            _stat("Parent not notified", sum(1 for i in incidents if not i.parent_notified)),
            _stat("DCFS-reportable", sum(1 for i in incidents if i.dcfs_notification_required)),
            _stat("DCFS not yet notified",
                  sum(1 for i in incidents if i.dcfs_notification_required and not i.dcfs_notified_at)),
            _stat("Medication doses given", len(doses)),
        ],
        "tables": [
            _table("incident_types", "Incidents by type", _cols(("type", "Type"), ("count", "Incidents")),
                   [{"type": t, "count": n} for t, n in sorted(by_type.items())]),
            _table("incidents", "Incident log", _cols(
                ("date", "Date"), ("child", "Child"), ("type", "Type"), ("parent_notified", "Parent notified"),
                ("dcfs_required", "DCFS required"), ("dcfs_notified", "DCFS notified"),
                ("staff_signed", "Staff signed"),
            ), incident_rows),
            _table("medications", "Medication doses given", _cols(
                ("child", "Child"), ("medication", "Medication"), ("doses_given", "Doses given"),
            ), dose_rows),
        ],
    }


# ── Billing (admin only) ──────────────────────────────────────

def billing_report(db: Session, start: date, end: date, today: Optional[date] = None) -> Dict:
    today = today or date.today()
    zero = Decimal("0.00")
    billed = (
        db.query(Invoice)
        .filter(Invoice.status != "void", Invoice.period_start >= start, Invoice.period_start <= end)
        .all()
    )
    payments = (
        db.query(Payment)
        .filter(Payment.status == "succeeded", Payment.paid_on >= start, Payment.paid_on <= end)
        .all()
    )
    open_invoices = db.query(Invoice).filter(Invoice.status == "open").all()

    by_method: Dict[str, Dict] = defaultdict(lambda: {"count": 0, "amount": zero})
    for p in payments:
        by_method[p.method]["count"] += 1
        by_method[p.method]["amount"] += money(p.amount)

    families: Dict = defaultdict(lambda: {"billed": zero, "paid": zero, "balance": zero, "oldest_overdue": None})
    for inv in billed:
        families[inv.parent_id]["billed"] += money(inv.total)
    for p in payments:
        families[p.parent_id]["paid"] += money(p.amount)
    for inv in open_invoices:
        fam = families[inv.parent_id]
        due = balance_due(inv)
        fam["balance"] += due
        if due > 0 and inv.due_date < today and (fam["oldest_overdue"] is None or inv.due_date < fam["oldest_overdue"]):
            fam["oldest_overdue"] = inv.due_date

    parents = {p.id: p for p in db.query(Parent).filter(Parent.id.in_(list(families))).all()} if families else {}
    family_rows = sorted(
        (
            {
                "family": f"{parents[pid].last_name}, {parents[pid].first_name}" if pid in parents else "Unknown",
                "billed": _money_str(v["billed"]),
                "paid": _money_str(v["paid"]),
                "balance_due": _money_str(v["balance"]),
                "oldest_overdue": v["oldest_overdue"].isoformat() if v["oldest_overdue"] else "",
            }
            for pid, v in families.items()
        ),
        key=lambda r: r["family"].lower(),
    )
    overdue = [i for i in open_invoices if i.due_date < today and balance_due(i) > 0]
    return {
        "summary": [
            _stat("Billed", f"${money(sum((money(i.total) for i in billed), zero)):,.2f}"),
            _stat("Collected", f"${money(sum((money(p.amount) for p in payments), zero)):,.2f}"),
            _stat("Outstanding now", f"${money(sum((balance_due(i) for i in open_invoices), zero)):,.2f}"),
            _stat("Overdue now", f"${money(sum((balance_due(i) for i in overdue), zero)):,.2f}"),
            _stat("Overdue invoices", len(overdue)),
        ],
        "tables": [
            _table("families", "Family balances", _cols(
                ("family", "Family"), ("billed", "Billed in range"), ("paid", "Paid in range"),
                ("balance_due", "Balance due now"), ("oldest_overdue", "Oldest overdue due date"),
            ), family_rows),
            _table("payment_methods", "Payments by method", _cols(
                ("method", "Method"), ("count", "Payments"), ("amount", "Amount"),
            ), [{"method": m, "count": v["count"], "amount": _money_str(v["amount"])}
                for m, v in sorted(by_method.items())]),
        ],
    }


# ── Registry ──────────────────────────────────────────────────

REPORTS: Dict[str, Dict] = {
    "attendance": {"title": "Attendance", "admin_only": False, "build": attendance_report},
    "enrollment": {"title": "Enrollment & waitlist", "admin_only": False, "build": enrollment_report},
    "meals": {"title": "Meals (CACFP)", "admin_only": False, "build": meals_report},
    "health_safety": {"title": "Health & safety", "admin_only": False, "build": health_safety_report},
    "billing": {"title": "Billing", "admin_only": True, "build": billing_report},
}


def check_range(start: date, end: date) -> None:
    if end < start:
        raise ReportError("The end date is before the start date")
    if (end - start).days > MAX_RANGE_DAYS:
        raise ReportError(f"Pick a range of {MAX_RANGE_DAYS} days or less")


def build_report(db: Session, key: str, start: date, end: date) -> Dict:
    check_range(start, end)
    spec = REPORTS[key]
    build: Callable = spec["build"]
    body = build(db, start, end)
    return {"key": key, "title": spec["title"], "start": start.isoformat(), "end": end.isoformat(), **body}
