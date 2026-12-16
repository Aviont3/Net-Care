# Unified Calendar endpoint tests
# ============================================

from datetime import date, datetime, time, timedelta

from app.core.config import settings
from app.models.daily_operations import Activity, Attendance

BASE = f"{settings.API_V1_PREFIX}/calendar"


def _past_weekday(days_back: int = 7) -> date:
    d = date.today() - timedelta(days=days_back)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


class TestMonthOverview:
    def test_returns_every_day_of_the_month(self, client, auth_headers):
        r = client.get(f"{BASE}/month", params={"year": 2026, "month": 2}, headers=auth_headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["year"] == 2026 and body["month"] == 2
        assert len(body["days"]) == 28
        assert body["days"][0]["date"] == "2026-02-01"

    def test_future_days_and_weekends_are_not_flagged(self, client, auth_headers, test_child):
        future = date.today() + timedelta(days=40)
        r = client.get(f"{BASE}/month", params={"year": future.year, "month": future.month}, headers=auth_headers)
        assert {d["status"] for d in r.json()["days"] if d["date"] > date.today().isoformat()} == {"normal"}

        past = _past_weekday(30)
        days = client.get(f"{BASE}/month", params={"year": past.year, "month": past.month}, headers=auth_headers).json()["days"]
        by_date = {d["date"]: d for d in days}
        # A past weekday with nobody checked in needs attention; a weekend does not.
        assert by_date[past.isoformat()]["status"] == "attention"
        for d in days:
            if date.fromisoformat(d["date"]).weekday() >= 5:
                assert d["status"] == "normal"

    def test_counts_attendance_and_meals(self, client, db, auth_headers, test_user, test_child):
        day = _past_weekday()
        db.add(Attendance(child_id=test_child.id, attendance_date=day, check_in_time=time(8, 0),
                          check_in_by_name="Jane", recorded_by=test_user.id))
        db.add(Activity(child_id=test_child.id, activity_date=day, activity_time=datetime.combine(day, time(12)),
                        activity_type="meal", meal_type="lunch", activity_name="Lunch", logged_by=test_user.id))
        db.commit()
        days = client.get(f"{BASE}/month", params={"year": day.year, "month": day.month}, headers=auth_headers).json()["days"]
        cell = next(d for d in days if d["date"] == day.isoformat())
        assert cell["attendance_count"] == 1 and cell["meal_count"] == 1 and cell["status"] == "normal"


class TestDayDetail:
    def test_day_detail_lists_records(self, client, db, auth_headers, test_user, test_child):
        day = _past_weekday()
        db.add(Attendance(child_id=test_child.id, attendance_date=day, check_in_time=time(8, 0),
                          check_in_by_name="Jane", recorded_by=test_user.id))
        db.commit()
        r = client.get(f"{BASE}/day", params={"date": day.isoformat()}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["attendance"][0]["child_name"] == "Emma Johnson"
        assert r.json()["summary"]["total_attendance"] == 1


class TestChildMonth:
    def test_child_month_and_unknown_child(self, client, auth_headers, test_child):
        r = client.get(f"{BASE}/child/{test_child.id}/month", params={"year": 2026, "month": 3}, headers=auth_headers)
        assert r.status_code == 200 and len(r.json()["days"]) == 31
        import uuid
        missing = client.get(f"{BASE}/child/{uuid.uuid4()}/month", params={"year": 2026, "month": 3}, headers=auth_headers)
        assert missing.status_code == 404
