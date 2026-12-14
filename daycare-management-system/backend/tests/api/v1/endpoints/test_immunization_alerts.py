# Child Immunization Expiration Alert Tests
# ============================================

from datetime import date, timedelta

from fastapi import status

from app.core.config import settings
from app.models.child import Child
from app.models.compliance import ImmunizationRecord
from app.models.compliance_monitoring import ComplianceAlert
from app.services.credential_compliance import generate_credential_alerts, generate_immunization_alerts

TODAY = date(2026, 12, 14)
BASE = f"{settings.API_V1_PREFIX}/compliance"


def add_record(db, child, vaccine, expires_in_days, given_days_ago=200):
    rec = ImmunizationRecord(
        child_id=child.id,
        vaccine_name=vaccine,
        administration_date=TODAY - timedelta(days=given_days_ago),
        expiration_date=None if expires_in_days is None else TODAY + timedelta(days=expires_in_days),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def open_imm_alerts(db):
    return (
        db.query(ComplianceAlert)
        .filter(
            ComplianceAlert.is_resolved == False,  # noqa: E712
            ComplianceAlert.alert_type.in_(["expiring_immunization", "expired_immunization"]),
        )
        .all()
    )


class TestImmunizationAlerts:
    def test_windows_and_expired(self, db, test_child):
        add_record(db, test_child, "Flu", 20)        # 30-day window
        add_record(db, test_child, "DTaP", 75)       # 90-day window
        add_record(db, test_child, "MMR", -1)        # lapsed
        add_record(db, test_child, "Hep B", 400)     # fine
        add_record(db, test_child, "Polio", None)    # no expiration

        summary = generate_immunization_alerts(db, TODAY)
        assert summary["alerts_created"] == 3
        got = sorted((a.alert_type, a.severity) for a in open_imm_alerts(db))
        assert got == [
            ("expired_immunization", "critical"),
            ("expiring_immunization", "high"),
            ("expiring_immunization", "low"),
        ]
        flu = [a for a in open_imm_alerts(db) if "Flu" in a.description][0]
        assert "Emma Johnson" in flu.description
        assert flu.entity_type == "immunization_record"

    def test_rerun_is_idempotent_and_escalates(self, db, test_child):
        add_record(db, test_child, "Flu", 45)
        generate_immunization_alerts(db, TODAY)
        again = generate_immunization_alerts(db, TODAY)
        assert (again["alerts_created"], again["alerts_updated"]) == (0, 0)
        [alert] = open_imm_alerts(db)
        assert alert.severity == "medium"

        later = generate_immunization_alerts(db, TODAY + timedelta(days=20))
        assert later["alerts_updated"] == 1
        [alert] = open_imm_alerts(db)
        assert alert.severity == "high"

    def test_new_dose_resolves_alert(self, db, test_child):
        add_record(db, test_child, "Flu", -10, given_days_ago=375)
        generate_immunization_alerts(db, TODAY)
        assert len(open_imm_alerts(db)) == 1

        add_record(db, test_child, "flu ", 355, given_days_ago=0)  # same vaccine, different spelling
        summary = generate_immunization_alerts(db, TODAY)
        assert summary["alerts_resolved"] == 1
        assert open_imm_alerts(db) == []

    def test_unenrolled_child_alerts_resolve(self, db, test_child):
        add_record(db, test_child, "Flu", 10)
        generate_immunization_alerts(db, TODAY)
        test_child.is_active = False
        db.commit()
        generate_immunization_alerts(db, TODAY)
        assert open_imm_alerts(db) == []

    def test_credential_and_immunization_checks_leave_each_other_alone(self, db, test_child, test_user):
        add_record(db, test_child, "Flu", 10)
        generate_immunization_alerts(db, TODAY)
        generate_credential_alerts(db, TODAY)  # test_user has no credentials -> missing alerts
        assert len(open_imm_alerts(db)) == 1
        generate_immunization_alerts(db, TODAY)
        missing = db.query(ComplianceAlert).filter(
            ComplianceAlert.alert_type == "missing_credential",
            ComplianceAlert.is_resolved == False,  # noqa: E712
        ).count()
        assert missing == 3

    def test_other_children_counted(self, db, test_child):
        sibling = Child(first_name="Leo", last_name="Johnson", date_of_birth=date(2022, 3, 1),
                        gender="male", enrollment_date=date(2024, 1, 10), is_active=True)
        db.add(sibling)
        db.commit()
        add_record(db, sibling, "Flu", 5)
        summary = generate_immunization_alerts(db, TODAY)
        assert summary["children_checked"] == 2
        assert "Leo Johnson" in open_imm_alerts(db)[0].description


class TestImmunizationCheckEndpoint:
    def test_requires_admin(self, client, auth_headers):
        response = client.post(f"{BASE}/alerts/immunization-check", headers=auth_headers)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_admin_run(self, client, admin_headers, db, test_child):
        rec = ImmunizationRecord(
            child_id=test_child.id, vaccine_name="Flu",
            administration_date=date.today() - timedelta(days=340),
            expiration_date=date.today() + timedelta(days=25),
        )
        db.add(rec)
        db.commit()
        response = client.post(f"{BASE}/alerts/immunization-check", headers=admin_headers)
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["alerts_created"] == 1
