# Daily privacy upkeep runner (#28, #31)
# ============================================
# A small loop inside the API process, like the billing and enrollment
# schedulers. Once a day, after MAINTENANCE_RUN_HOUR in the center's time
# zone, it:
#   1. raises unusual-access alerts and drops access logs past retention
#      (same work as scripts/scan_access.py)
#   2. deletes photos of children withdrawn more than 90 days ago
#      (same work as scripts/purge_media.py)
# Both jobs are idempotent (alerts are deduplicated per account per day,
# purged photos are gone), so a restart or a second instance is harmless.
# Off unless MAINTENANCE_SCHEDULER_ENABLED is true.

import asyncio
import logging
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

from app.core.config import settings

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 60 * 60
_task: Optional[asyncio.Task] = None
_last_run: Optional[date] = None


def is_running() -> bool:
    return _task is not None and not _task.done()


def _local_now() -> datetime:
    try:
        return datetime.now(ZoneInfo(settings.CENTER_TIMEZONE))
    except Exception:
        return datetime.now()


def due(now: Optional[datetime] = None) -> bool:
    now = now or _local_now()
    return now.hour >= settings.MAINTENANCE_RUN_HOUR and _last_run != now.date()


def run_once() -> dict:
    """Run both daily jobs now. Each job's failure is logged, not raised."""
    from app.database import SessionLocal
    from app.services.access_monitor import purge_old_access_logs, scan_access
    from app.services.media import purge_disenrolled_media

    result: dict = {}
    db = SessionLocal()
    try:
        try:
            alerts = scan_access(db)
            result["alerts_created"] = len(alerts)
            result["logs_purged"] = purge_old_access_logs(db)
        except Exception:
            logger.exception("Access scan failed")
            db.rollback()
            result["access_error"] = True
        try:
            result["media"] = purge_disenrolled_media(db)
        except Exception:
            logger.exception("Photo purge failed")
            db.rollback()
            result["media_error"] = True
    finally:
        db.close()
    logger.info("Daily privacy upkeep: %s", result)
    return result


async def _loop() -> None:
    global _last_run
    while True:
        now = _local_now()
        if due(now):
            await asyncio.to_thread(run_once)
            _last_run = now.date()
        await asyncio.sleep(INTERVAL_SECONDS)


def start() -> None:
    global _task
    if not settings.MAINTENANCE_SCHEDULER_ENABLED or is_running():
        return
    _task = asyncio.get_event_loop().create_task(_loop())
    logger.info("Maintenance scheduler started")


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except (asyncio.CancelledError, Exception):
            pass
        _task = None
