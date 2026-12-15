"""
Delete photos of children disenrolled more than 90 days ago (#28).

    python -m scripts.purge_media            # delete
    python -m scripts.purge_media --dry-run  # report only

Schedule it daily (e.g. a Railway cron job).
"""
import json
import sys

from app.database import SessionLocal
from app.services.media import purge_disenrolled_media


def main() -> None:
    db = SessionLocal()
    try:
        print(json.dumps(purge_disenrolled_media(db, dry_run="--dry-run" in sys.argv)))
    finally:
        db.close()


if __name__ == "__main__":
    main()
