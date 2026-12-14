"""
Daily billing job (#40).

Run once a day from a scheduler (for example a cron job on the host):

    python -m app.jobs.billing_run
    python -m app.jobs.billing_run --dry-run
    python -m app.jobs.billing_run --date 2027-01-01

It creates the month's invoices when automatic invoices are turned on in
Billing rules, and adds late fees when those are on. Running it more than
once a day is harmless. Nothing is charged or sent to anyone.
"""
import argparse
import json
import sys
from datetime import date
from typing import List, Optional

from sqlalchemy.orm import Session

from app.services.billing import run_scheduled_billing


def run(db: Session, argv: Optional[List[str]] = None) -> dict:
    parser = argparse.ArgumentParser(prog="python -m app.jobs.billing_run", description="Daily billing job")
    parser.add_argument("--date", dest="run_date", type=date.fromisoformat, default=None,
                        help="Run as if today were this date (YYYY-MM-DD)")
    parser.add_argument("--dry-run", action="store_true", help="Show what would happen; save nothing")
    args = parser.parse_args(argv)
    return run_scheduled_billing(db, run_date=args.run_date or date.today(), dry_run=args.dry_run)


def main(argv: Optional[List[str]] = None) -> int:
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        summary = run(db, argv)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    print(json.dumps(summary, default=str, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
