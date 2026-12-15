# Enrollment CRM daily job runner (#43, PR 3)
# ============================================
# A small loop inside the API process that runs waitlist_service.run_daily
# about once an hour. Every step is idempotent (an offer expires once, each
# reminder is sent once, check-ins go out at most every 30 days), so extra
# runs or a second instance are harmless. Off unless
# ENROLLMENT_SCHEDULER_ENABLED is true.

import asyncio
import logging
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 60 * 60
_task: Optional[asyncio.Task] = None


def is_running() -> bool:
    return _task is not None and not _task.done()


def _run_once() -> None:
    from app.database import SessionLocal
    from app.services.waitlist_service import run_daily

    db = SessionLocal()
    try:
        result = run_daily(db)
        if any(result.values()):
            logger.info("Enrollment job: %s", result)
    except Exception:  # never let the loop die
        logger.exception("Enrollment daily job failed")
        db.rollback()
    finally:
        db.close()


async def _loop() -> None:
    while True:
        await asyncio.to_thread(_run_once)
        await asyncio.sleep(INTERVAL_SECONDS)


def start() -> None:
    global _task
    if not settings.ENROLLMENT_SCHEDULER_ENABLED or is_running():
        return
    _task = asyncio.get_event_loop().create_task(_loop())
    logger.info("Enrollment scheduler started")


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except (asyncio.CancelledError, Exception):
            pass
        _task = None
