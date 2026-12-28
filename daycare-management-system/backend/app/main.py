
# FILE: backend/app/main.py
# FastAPI Application Entry Point


import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.startup_checks import check_settings
from app.middleware.security import RateLimitMiddleware, SecurityHeadersMiddleware, CSRFMiddleware
from app.middleware.access_log import AccessLogMiddleware
from app.api.v1.router import api_router

check_settings(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """
    Background jobs that run inside the API process. Each start() does nothing
    unless its setting is on: BILLING_SCHEDULER_ENABLED,
    ENROLLMENT_SCHEDULER_ENABLED (#43), VAPID keys (#38) and
    MAINTENANCE_SCHEDULER_ENABLED (#28, #31).
    """
    from app.services import billing_scheduler, enrollment_scheduler, maintenance_scheduler, push_scheduler

    jobs = (billing_scheduler, enrollment_scheduler, push_scheduler, maintenance_scheduler)
    for job in jobs:
        job.start()
    yield
    for job in jobs:
        await job.stop()


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Daycare Management System for Netta's Bounce Around Daycare LLC - Chicago, IL",
    version="1.0.0",
    # The full endpoint list is for developers, not for visitors to a live server.
    openapi_url=None if settings.is_production else f"{settings.API_V1_PREFIX}/openapi.json",
    lifespan=lifespan,
)

# Middleware stack — order matters!
# In Starlette, middleware added LAST wraps outermost (processes request first).
# CORSMiddleware MUST be outermost to handle OPTIONS preflight before other
# middleware can interfere. So we add it LAST.

# 0. Innermost: record-access audit trail (#31), sees the final status code
app.add_middleware(AccessLogMiddleware)
# 1. Security headers (wraps response)
app.add_middleware(SecurityHeadersMiddleware)
# 2. CSRF protection (validates origin on state-changing requests)
app.add_middleware(CSRFMiddleware)
# 3. Rate limiting
app.add_middleware(
    RateLimitMiddleware,
    requests_per_minute=settings.RATE_LIMIT_PER_MINUTE,
    login_requests_per_minute=settings.LOGIN_RATE_LIMIT_PER_MINUTE,
)
# 4. CORS — outermost (added last). Handles OPTIONS preflight before
#    any other middleware processes the request.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Uploaded files are NOT served publicly. Photos are reached only through
# signed, expiring links at /api/v1/media/<token> (#28, app/services/media.py).
# Files live in local backend/uploads (dev) or a private bucket
# (STORAGE_BACKEND=s3, production); see app/services/storage.py.
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")
if settings.STORAGE_BACKEND.lower() == "local":
    os.makedirs(UPLOAD_DIR, exist_ok=True)

# Include API routes
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "message": "Netta's Bounce Around Daycare Management System API",
        "status": "online",
        "version": "1.0.0",
    }

@app.get("/health")
@app.get(f"{settings.API_V1_PREFIX}/health")
async def health_check():
    """Health check for monitoring and the Railway deploy healthcheck"""
    return {"status": "healthy"}
