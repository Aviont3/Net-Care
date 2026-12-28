"""Record-access audit trail (#31).

After every API request that resolved a signed-in user, write one access_log
row: who, method, path, result, which child (when the path or query names
one) and whether the record is sensitive. Request bodies and query strings
are never stored. A failed write is logged and swallowed, so auditing can
never break the request itself.
"""
import logging
import re
import uuid

from fastapi import Request
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.client_ip import client_ip
from app.core.config import settings
from app.database import get_db

logger = logging.getLogger(__name__)

_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_CHILD_IN_PATH = re.compile(rf"/(?:children|child)/({_UUID})")

# Paths that hold health, safety or custody details, or bulk copies of them.
SENSITIVE_MARKERS = (
    "/medications",
    "/incidents",
    "/custody",
    "/data-export",
    "immunization",
    "medical",
    "allerg",
    "/health-",
)

SKIP_PATHS = ("/health", f"{settings.API_V1_PREFIX}/health")


def is_sensitive(path: str) -> bool:
    lowered = path.lower()
    return any(marker in lowered for marker in SENSITIVE_MARKERS)


def child_id_from(request: Request):
    match = _CHILD_IN_PATH.search(request.url.path)
    raw = match.group(1) if match else request.query_params.get("child_id")
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


def _write(request: Request, row: dict) -> None:
    from app.models.audit import AccessLog

    # Use the same session factory as the endpoints, so tests' overrides apply.
    factory = request.app.dependency_overrides.get(get_db, get_db)
    gen = factory()
    db = next(gen)
    try:
        db.add(AccessLog(**row))
        db.commit()
    except Exception:  # noqa: BLE001 - auditing must never break a request
        logger.exception("Could not write access_log row for %s", row.get("path"))
        db.rollback()
    finally:
        try:
            next(gen)
        except StopIteration:
            pass


class AccessLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        if not settings.ACCESS_LOG_ENABLED or request.method == "OPTIONS":
            return response
        path = request.url.path
        if path in SKIP_PATHS or not path.startswith(settings.API_V1_PREFIX):
            return response

        user_id = getattr(request.state, "access_user_id", None)
        if user_id is None:
            # Anonymous calls (login, public forms, signed media) are not
            # record access by a person we can name; rate limits cover them.
            return response

        row = {
            "user_id": user_id,
            "role": getattr(request.state, "access_user_role", None),
            "method": request.method,
            "path": path[:500],
            "status_code": response.status_code,
            "child_id": child_id_from(request),
            "is_sensitive": is_sensitive(path),
            "ip_address": client_ip(request),
            "user_agent": (request.headers.get("user-agent") or "")[:255],
        }
        await run_in_threadpool(_write, request, row)
        return response
