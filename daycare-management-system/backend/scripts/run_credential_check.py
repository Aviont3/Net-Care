#!/usr/bin/env python3
"""
Refresh staff credential expiration alerts.

Creates 90/60/30-day warnings, expired and missing-credential alerts, and
resolves alerts for credentials that were renewed. Meant to run once a day
(for example as a Railway cron job); safe to run more often.

Usage (from backend/ directory):
    python scripts/run_credential_check.py
"""
import json
import os
import sys

# Allow running from the backend/ directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal
from app.services.credential_compliance import generate_credential_alerts


def main() -> None:
    db = SessionLocal()
    try:
        summary = generate_credential_alerts(db)
    finally:
        db.close()
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
