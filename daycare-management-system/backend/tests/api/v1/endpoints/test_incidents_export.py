# Incident Report Inspection Export & Trend Tests
# ============================================

import csv
import io
from datetime import date, datetime, time

from fastapi import status

from app.core.config import settings
from app.models.health_safety import IncidentReport

BASE = f"{settings.API_V1_PREFIX}/incidents"


def make_report(db, child, reporter, **overrides):
    fields = dict(
        child_id=child.id,
        incident_date=date(2026, 11, 3),
        incident_time=time(10, 15),
        incident_type="injury",
        description="Fell from the climbing frame",
        circumstances="Outdoor play",
        injury_description="Scraped knee",
        body_part_affected="Knee",
        action_taken="Cleaned and bandaged",
        reported_by=reporter.id,
    )
    fields.update(overrides)
    report = IncidentReport(**fields)
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def read_csv(response):
    return list(csv.DictReader(io.StringIO(response.text)))


class TestIncidentCsvExport:
    def test_export_includes_names_and_notification_status(self, client, auth_headers, db, test_child, test_user):
        make_report(
            db, test_child, test_user,
            parent_notified=True,
            parent_notified_at=datetime(2026, 11, 3, 10, 40),
            parent_notification_method="phone",
            dcfs_notification_required=True,
        )
        response = client.get(f"{BASE}/export/csv", headers=auth_headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.headers["content-type"].startswith("text/csv")
        assert "attachment;" in response.headers["content-disposition"]

        [row] = read_csv(response)
        assert row["Child"] == "Emma Johnson"
        assert row["Reported By"] == "Test User"
        assert row["Incident Date"] == "2026-11-03"
        assert row["Incident Time"] == "10:15"
        assert row["Parent Notified"] == "Yes"
        assert row["Parent Notified At"] == "2026-11-03 10:40"
        assert row["Parent Notification Method"] == "phone"
        assert row["DCFS Notification Required"] == "Yes"
        assert row["DCFS Notified At"] == ""

    def test_date_range_and_type_filters(self, client, auth_headers, db, test_child, test_user):
        make_report(db, test_child, test_user, incident_date=date(2026, 9, 30))
        make_report(db, test_child, test_user, incident_date=date(2026, 10, 15))
        make_report(db, test_child, test_user, incident_date=date(2026, 10, 20), incident_type="illness")
        make_report(db, test_child, test_user, incident_date=date(2026, 11, 1))

        response = client.get(
            f"{BASE}/export/csv",
            params={"start_date": "2026-10-01", "end_date": "2026-10-31"},
            headers=auth_headers,
        )
        assert [r["Incident Date"] for r in read_csv(response)] == ["2026-10-15", "2026-10-20"]
        assert "Incident_Reports_2026-10-01_to_2026-10-31.csv" in response.headers["content-disposition"]

        response = client.get(
            f"{BASE}/export/csv",
            params={"start_date": "2026-10-01", "end_date": "2026-10-31", "incident_type": "illness"},
            headers=auth_headers,
        )
        assert [r["Incident Type"] for r in read_csv(response)] == ["illness"]

    def test_rows_are_oldest_first(self, client, auth_headers, db, test_child, test_user):
        make_report(db, test_child, test_user, incident_date=date(2026, 11, 2), incident_time=time(9, 0))
        make_report(db, test_child, test_user, incident_date=date(2026, 11, 1), incident_time=time(15, 0))
        make_report(db, test_child, test_user, incident_date=date(2026, 11, 1), incident_time=time(8, 0))
        rows = read_csv(client.get(f"{BASE}/export/csv", headers=auth_headers))
        assert [(r["Incident Date"], r["Incident Time"]) for r in rows] == [
            ("2026-11-01", "08:00"), ("2026-11-01", "15:00"), ("2026-11-02", "09:00"),
        ]

    def test_formula_text_is_escaped(self, client, auth_headers, db, test_child, test_user):
        make_report(
            db, test_child, test_user,
            description='=HYPERLINK("http://example.invalid","click")',
            witnesses="+1 555 0100",
            action_taken="-ice pack",
        )
        [row] = read_csv(client.get(f"{BASE}/export/csv", headers=auth_headers))
        assert row["Description"].startswith("'=")
        assert row["Witnesses"] == "'+1 555 0100"
        assert row["Action Taken"] == "'-ice pack"
        assert row["Circumstances"] == "Outdoor play"

    def test_empty_export_has_header_only(self, client, auth_headers):
        response = client.get(f"{BASE}/export/csv", headers=auth_headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.text.splitlines()[0].startswith("Report ID,Incident Date")
        assert read_csv(response) == []

    def test_reversed_range_is_rejected(self, client, auth_headers):
        response = client.get(
            f"{BASE}/export/csv",
            params={"start_date": "2026-11-30", "end_date": "2026-11-01"},
            headers=auth_headers,
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_requires_login(self, client):
        response = client.get(f"{BASE}/export/csv")
        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)


class TestIncidentTrends:
    def test_statistics_include_trends(self, client, auth_headers, db, test_child, test_user):
        # Mon Nov 2 2026 morning, knee
        make_report(db, test_child, test_user, incident_date=date(2026, 11, 2), incident_time=time(9, 30))
        # Mon Nov 9 midday, knee (case and spacing differ)
        make_report(db, test_child, test_user, incident_date=date(2026, 11, 9),
                    incident_time=time(12, 0), body_part_affected=" knee ")
        # Wed Oct 14 afternoon, head
        make_report(db, test_child, test_user, incident_date=date(2026, 10, 14),
                    incident_time=time(15, 45), body_part_affected="Head")
        # Illness with no body part, evening
        make_report(db, test_child, test_user, incident_date=date(2026, 10, 16),
                    incident_time=time(17, 5), incident_type="illness", body_part_affected=None)

        response = client.get(f"{BASE}/statistics/summary", headers=auth_headers)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["total_incidents"] == 4
        trends = body["trends"]
        assert trends["by_month"] == {"2026-10": 2, "2026-11": 2}
        assert trends["by_weekday"] == {"Monday": 2, "Wednesday": 1, "Friday": 1}
        assert trends["by_time_of_day"] == {
            "Morning (before 11am)": 1,
            "Midday (11am-2pm)": 1,
            "Afternoon (2pm-5pm)": 1,
            "Evening (5pm and later)": 1,
        }
        assert trends["by_body_part"] == {"knee": 2, "head": 1}

    def test_trends_respect_date_range(self, client, auth_headers, db, test_child, test_user):
        make_report(db, test_child, test_user, incident_date=date(2026, 10, 14))
        make_report(db, test_child, test_user, incident_date=date(2026, 11, 9))
        body = client.get(
            f"{BASE}/statistics/summary",
            params={"start_date": "2026-11-01"},
            headers=auth_headers,
        ).json()
        assert body["trends"]["by_month"] == {"2026-11": 1}

    def test_trends_empty(self, client, auth_headers):
        body = client.get(f"{BASE}/statistics/summary", headers=auth_headers).json()
        assert body["trends"] == {"by_month": {}, "by_weekday": {}, "by_time_of_day": {}, "by_body_part": {}}
