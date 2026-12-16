# Daily billing job runner (#40)
# ============================================
# A small loop inside the API process that runs run_daily_billing about
# once an hour. The job itself is idempotent (invoices once per billing
# day, one late fee per invoice), so extra runs or a second instance are
# harmless. Off unless BILLING_SCHEDULER_ENABLED is true.

import asyncio
import logging
from datetime import date
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 60 * 60
_task: Optional[asyncio.Task] = None


def is_running() -> bool:
    return _task is not None and not _task.done()


def _run_once() -> None:
    from app.database import SessionLocal
    from app.services.billing import run_daily_billing

    db = SessionLocal()
    try:
        result = run_daily_billing(db, date.today())
        generated = result["generated"]
        if generated or result["late_fees"]["applied"]:
            logger.info(
                "Billing job: %s invoices, %s emails, %s late fees",
                len(generated["created"]) if generated else 0,
                result["emails_sent"],
                len(result["late_fees"]["applied"]),
            )
    except Exception:  # never let the loop die
        logger.exception("Daily billing job failed")
        db.rollback()
    finally:
        db.close()
    _run_plan_upkeep()


def _run_plan_upkeep() -> None:
    """Net Care plan: trial reminders and the per-child count (#99)."""
    from app.database import SessionLocal
    from app.services.provider_plan import run_daily_upkeep

    db = SessionLocal()
    try:
        result = run_daily_upkeep(db)
        if result["emails"] or result["children"]:
            logger.info("Plan upkeep: %s", result)
    except Exception:
        logger.exception("Plan upkeep failed")
        db.rollback()
    finally:
        db.close()


async def _loop() -> None:
    while True:
        await asyncio.to_thread(_run_once)
        await asyncio.sleep(INTERVAL_SECONDS)


def start() -> None:
    global _task
    if not settings.BILLING_SCHEDULER_ENABLED or is_running():
        return
    _task = asyncio.get_event_loop().create_task(_loop())
    logger.info("Billing scheduler started")


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except (asyncio.CancelledError, Exception):
            pass
        _task = None
