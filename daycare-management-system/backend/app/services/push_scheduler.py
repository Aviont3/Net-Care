# Push notification sender (#38)
# ============================================
# A small loop inside the API process that sends queued pushes every
# PUSH_SEND_INTERVAL_SECONDS. Rows are claimed before sending, so a second
# API instance is harmless. Runs only when VAPID keys are configured.

import asyncio
import logging
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

_task: Optional[asyncio.Task] = None


def is_running() -> bool:
    return _task is not None and not _task.done()


def _run_once() -> None:
    from app.database import SessionLocal
    from app.services.push import deliver_due

    db = SessionLocal()
    try:
        stats = deliver_due(db)
        if stats["sent"] or stats["failed"]:
            logger.info("Push sender: %s sent, %s skipped, %s failed", stats["sent"], stats["skipped"], stats["failed"])
    except Exception:  # never let the loop die
        logger.exception("Push sender failed")
        db.rollback()
    finally:
        db.close()


async def _loop() -> None:
    while True:
        await asyncio.to_thread(_run_once)
        await asyncio.sleep(max(2, settings.PUSH_SEND_INTERVAL_SECONDS))


def start() -> None:
    global _task
    from app.services.push import enabled

    if not enabled() or is_running():
        return
    _task = asyncio.get_event_loop().create_task(_loop())
    logger.info("Push sender started")


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except (asyncio.CancelledError, Exception):
            pass
        _task = None
