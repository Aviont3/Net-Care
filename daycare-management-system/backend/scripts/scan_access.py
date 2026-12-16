"""
Raise access anomaly alerts and purge old access logs (#31).

    python -m scripts.scan_access

Runs daily inside the API when MAINTENANCE_SCHEDULER_ENABLED=true
(app/services/maintenance_scheduler.py), or schedule this script as a cron
job, early morning. Alerts appear with
the other compliance alerts on the director's dashboard.
"""
import json

from app.database import SessionLocal
from app.services.access_monitor import purge_old_access_logs, scan_access


def main() -> None:
    db = SessionLocal()
    try:
        alerts = scan_access(db)
        purged = purge_old_access_logs(db)
        print(json.dumps({"alerts_created": len(alerts), "logs_purged": purged}))
    finally:
        db.close()


if __name__ == "__main__":
    main()
