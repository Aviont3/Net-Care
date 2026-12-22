"""The visitor's address, for rate limits and the access log."""
from fastapi import Request

from app.core.config import settings


def client_ip(request: Request) -> str:
    """
    Behind a hosting proxy, read the one header the proxy itself sets
    (TRUSTED_IP_HEADER; X-Real-IP on Railway, which replaces any copy the
    visitor sends). X-Forwarded-For is never used here: a visitor can start
    that list with made-up addresses and dodge every per-address limit.
    """
    if settings.TRUSTED_IP_HEADER:
        value = (request.headers.get(settings.TRUSTED_IP_HEADER) or "").strip()
        if value:
            return value[:64]
    return request.client.host if request.client else "unknown"
