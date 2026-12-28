"""Security middleware for Net-Care API.
Implements: rate limiting (#7), CSRF protection (#8), security headers (#6, #11).
"""
import time
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.client_ip import client_ip
from app.core.config import settings


# ============================================
# RATE LIMITING (Issue #7)
# ============================================
# Requests that try a secret (a password, invite code or setup token) get the
# strict limit, counted apart from ordinary page loads.
SECRET_PATHS = tuple(
    f"{settings.API_V1_PREFIX}/auth/{p}"
    for p in ("login", "setup", "parent/activate", "verify-password", "forgot-password", "reset-password")
)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Simple in-memory rate limiter, per client address:
    - general endpoints: requests_per_minute
    - sign-in and other secret-checking endpoints: login_requests_per_minute,
      on their own counter

    Note: For multi-process production, replace with Redis-backed limiter.
    """

    # Shared across instances so tests (and future admin tooling) can reset it.
    requests: dict = {}
    MAX_KEYS = 20_000

    def __init__(self, app, requests_per_minute: int = 300, login_requests_per_minute: int = 30):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.login_requests_per_minute = login_requests_per_minute

    @classmethod
    def reset(cls) -> None:
        """Clear all recorded request timestamps."""
        cls.requests.clear()

    @classmethod
    def _forget_idle(cls, now: float) -> None:
        for key in [k for k, hits in cls.requests.items() if not hits or now - hits[-1] >= 60]:
            del cls.requests[key]

    async def dispatch(self, request: Request, call_next):
        now = time.time()
        strict = request.url.path.rstrip("/") in SECRET_PATHS
        key = ("secret" if strict else "general", client_ip(request))
        limit = self.login_requests_per_minute if strict else self.requests_per_minute

        if len(self.requests) > self.MAX_KEYS:
            self._forget_idle(now)
        hits = [t for t in self.requests.get(key, ()) if now - t < 60]
        self.requests[key] = hits
        if len(hits) >= limit:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please try again later."},
                headers={"Retry-After": "60"},
            )

        hits.append(now)
        return await call_next(request)


# ============================================
# CSRF PROTECTION (Issue #8)
# ============================================
class CSRFMiddleware(BaseHTTPMiddleware):
    """
    CSRF protection via Origin/Referer validation.

    For JWT Bearer-token APIs, CSRF is less of a concern since tokens
    aren't auto-sent by browsers. However, this adds defense-in-depth
    by validating the Origin header on state-changing requests (POST, PUT,
    PATCH, DELETE) to ensure they come from trusted origins.
    """

    UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    async def dispatch(self, request: Request, call_next):
        # Let CORS preflight through — OPTIONS must be handled by CORSMiddleware
        if request.method == "OPTIONS":
            return await call_next(request)

        if request.method in self.UNSAFE_METHODS:
            origin = request.headers.get("origin")
            referer = request.headers.get("referer")

            # Allow requests with no origin (e.g., server-to-server, mobile apps, curl)
            # Browsers always send Origin on cross-origin requests
            if origin:
                allowed_origins = settings.BACKEND_CORS_ORIGINS
                if isinstance(allowed_origins, str):
                    allowed_origins = [o.strip() for o in allowed_origins.split(",")]

                if origin not in allowed_origins:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "CSRF validation failed: origin not allowed"},
                    )
            elif referer:
                # Fallback: check referer if origin header not present
                parsed = urlparse(referer)
                referer_origin = f"{parsed.scheme}://{parsed.netloc}"
                allowed_origins = settings.BACKEND_CORS_ORIGINS
                if isinstance(allowed_origins, str):
                    allowed_origins = [o.strip() for o in allowed_origins.split(",")]

                if referer_origin not in allowed_origins:
                    return JSONResponse(
                        status_code=403,
                        content={"detail": "CSRF validation failed: referer not allowed"},
                    )

        response = await call_next(request)
        return response


# ============================================
# SECURITY HEADERS (Issues #6, #11)
# ============================================
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Add security headers to all responses:
    - Strict-Transport-Security (HSTS) — enforce HTTPS
    - X-Frame-Options — prevent clickjacking
    - X-Content-Type-Options — prevent MIME sniffing
    - X-XSS-Protection — legacy XSS filter
    - Referrer-Policy — limit referrer info leakage
    - Permissions-Policy — restrict browser features
    - Content-Security-Policy — restrict resource loading
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        # HSTS — enforce HTTPS (Issue #6)
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        # Prevent clickjacking
        response.headers["X-Frame-Options"] = "DENY"

        # Prevent MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"

        # XSS protection (legacy browsers)
        response.headers["X-XSS-Protection"] = "1; mode=block"

        # Referrer policy
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Permissions policy (restrict browser APIs)
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

        # Content Security Policy
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self'; "
            "connect-src 'self'"
        )

        return response
