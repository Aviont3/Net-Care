# Application Configuration

import os
import time
from typing import List, Union
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings
from pydantic import field_validator


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # Project Info
    PROJECT_NAME: str = "Netta's Bounce Around Daycare Management System"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    
    # Database
    DATABASE_URL: str
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # Security
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    REFRESH_SECRET_KEY: str = ""  # Falls back to SECRET_KEY if not set
    
    # Rate limits (requests per minute per client IP). E2E runs raise these
    # because one browser session makes many API calls from 127.0.0.1.
    # A whole center shares one address, so the general limit is roomy; wrong
    # passwords are also limited per account (app/core/throttle.py).
    RATE_LIMIT_PER_MINUTE: int = 300
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 30
    # Header in which the hosting proxy puts the visitor's address. Set only
    # to one the proxy always overwrites: X-Real-IP on Railway (the Dockerfile
    # sets it). Empty uses the connection's own address.
    TRUSTED_IP_HEADER: str = ""
    # Longest a sign-in can be kept alive by refreshing.
    SESSION_MAX_DAYS: int = 30
    # Needed once, to create the first admin on a production server
    # (POST /auth/setup with an X-Setup-Token header).
    SETUP_TOKEN: str = ""
    # Set by Railway on every deploy; treated as production.
    RAILWAY_ENVIRONMENT_NAME: str = ""

    # OpenAI
    OPENAI_API_KEY: str
    OPENAI_MODEL: str = "gpt-4"  # Can switch to gpt-3.5-turbo for cost savings
    
    # SendGrid Email
    SENDGRID_API_KEY: str
    SENDGRID_FROM_EMAIL: str = "noreply@nettasbounce.com"
    SENDGRID_FROM_NAME: str = "Netta's Bounce Around Daycare"
    # "console" logs emails instead of sending them (default, safe for dev/test).
    # Set to "sendgrid" in production once SENDGRID_API_KEY is real.
    EMAIL_BACKEND: str = "console"
    # Public URL of the frontend, used in links inside emails (waitlist status page).
    PUBLIC_APP_URL: str = "http://localhost:5173"
    # Center time zone for times shown to families (tour reminders).
    CENTER_TIMEZONE: str = "America/Chicago"
    # Runs the enrollment CRM's daily upkeep (expire offers, offer and tour
    # reminders, monthly waitlist check-ins) inside the API process.
    # Turn on in production; admins can also run it from the Waitlist page.
    ENROLLMENT_SCHEDULER_ENABLED: bool = False
    
    # Family billing (#40). Online payments stay off until STRIPE_SECRET_KEY
    # and STRIPE_WEBHOOK_SECRET are set; cash and check payments always work.
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    # Comma-separated Stripe Checkout payment methods: card, us_bank_account (ACH).
    STRIPE_PAYMENT_METHODS: str = "card,us_bank_account"
    # Where parents land after paying, and the link in invoice emails.
    FRONTEND_URL: str = "http://localhost:5173"
    # Runs the daily billing job (auto-generate invoices on the billing day,
    # apply late fees) inside the API process. Turn on in production.
    BILLING_SCHEDULER_ENABLED: bool = False

    # Web push notifications (#38). Off until both VAPID keys are set.
    # Generate a pair with: python scripts/generate_vapid_keys.py
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    # Contact the push services can reach if something goes wrong (mailto: or https:).
    VAPID_SUBJECT: str = "mailto:admin@example.com"
    # How often the push sender checks for queued notifications.
    PUSH_SEND_INTERVAL_SECONDS: int = 10

    # Net Care plan billing (#99): the provider paying Net Care for the app.
    # These are Net Care's own Stripe keys, not the daycare's (the
    # STRIPE_* keys above). Off until both are set: no trial banner, no
    # plan card, nothing charged.
    NETCARE_STRIPE_SECRET_KEY: str = ""
    NETCARE_STRIPE_WEBHOOK_SECRET: str = ""

    # Twilio SMS (Optional but recommended for emergency alerts)
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""
    
    # Upload storage (photos). "local" keeps files in backend/uploads, which
    # Railway wipes on every deploy. Production uses "s3": any S3-compatible
    # bucket (Cloudflare R2, AWS S3, Backblaze B2). See app/services/storage.py.
    STORAGE_BACKEND: str = "local"
    S3_BUCKET: str = ""
    S3_ENDPOINT_URL: str = ""  # e.g. https://<account>.r2.cloudflarestorage.com; empty for AWS
    S3_REGION: str = "auto"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_KEY_PREFIX: str = ""

    # Daily privacy upkeep inside the API process: unusual-access alerts plus
    # access-log retention (scripts/scan_access.py) and deleting photos 90 days
    # after withdrawal (scripts/purge_media.py). Turn on in production, or run
    # the two scripts from a cron job instead.
    MAINTENANCE_SCHEDULER_ENABLED: bool = False
    # Local hour (CENTER_TIMEZONE) after which the daily run happens.
    MAINTENANCE_RUN_HOUR: int = 3

    # AWS S3 for file storage (legacy, unused; see STORAGE_BACKEND / S3_*)
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_S3_BUCKET: str = "nettas-daycare-files"
    AWS_REGION: str = "us-east-1"
    
    # CORS
    BACKEND_CORS_ORIGINS: Union[str, List[str]] = "http://localhost:5173,http://localhost:3000,http://localhost:8000"

    # Daycare-specific settings
    DAYCARE_NAME: str = "Netta's Bounce Around Daycare LLC"
    DAYCARE_ADDRESS: str = "Chicago, IL"
    DAYCARE_PHONE: str = ""
    DAYCARE_EMAIL: str = ""
    OPERATING_HOURS_MORNING: str = "6:00 AM - 6:00 PM"
    OPERATING_HOURS_EVENING: str = "6:00 PM - 12:00 AM"
    MAX_CHILDREN_ENROLLMENT: int = 20
    CURRENT_ENROLLMENT: int = 15
    AGE_RANGE_MIN: str = "6 weeks"
    AGE_RANGE_MAX: str = "12 years"

    # Compliance
    # Someone who isn't a guardian needs a parent's signature to take a child.
    REQUIRE_PICKUP_SIGNATURE: bool = True
    # Off until the tablets have the initials screen. Old clients can still check out.
    REQUIRE_PICKUP_INITIALS: bool = False
    LATE_PICKUP_GRACE_MINUTES: int = 15  # Grace period before late fee
    LATE_PICKUP_FEE_PER_MINUTE: float = 1.00  # $1 per minute after grace
    VACCINE_GRACE_PERIOD_DAYS: int = 30  # New enrollment grace period
    DCFS_LICENSE_NUMBER: str = ""

    # Parent portal privacy (#27): staff entries reach parents only after this
    # delay, so a mistake can be fixed before a parent sees it. 5 by default;
    # a director can raise it (e.g. 15) for sensitive periods.
    PARENT_FEED_DELAY_MINUTES: int = 5

    # Record-access audit trail (#31). Every authenticated API call is logged
    # to access_log. Kept 3 years by default to match CACFP record retention
    # (the 1 year in #31 would delete logs a CACFP review can still ask for).
    ACCESS_LOG_ENABLED: bool = True
    ACCESS_LOG_RETENTION_DAYS: int = 1095
    # Alert when one account opens this many different children in an hour.
    ACCESS_ALERT_BULK_CHILDREN: int = 30
    # Sensitive records (medications, incidents, custody, exports) opened
    # outside these local hours raise an off-hours alert. 24h clock.
    BUSINESS_HOURS_START: int = 6
    BUSINESS_HOURS_END: int = 19

    # File Upload
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_FILE_EXTENSIONS: Union[str, List[str]] = ".pdf,.jpg,.jpeg,.png,.doc,.docx"

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and v:
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, list):
            return v
        return []

    @field_validator("ALLOWED_FILE_EXTENSIONS", mode="before")
    @classmethod
    def assemble_file_extensions(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and v:
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, list):
            return v
        return []
    
    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in ("production", "prod") or bool(self.RAILWAY_ENVIRONMENT_NAME)

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()


def use_center_timezone() -> None:
    """
    Make date.today() and datetime.now() mean the center's local day and time.
    Hosts run in UTC, where the day changes at 6 or 7 PM in Chicago, so evening
    check-outs and activities were filed under tomorrow. Timestamps stored with
    utcnow() are not affected.
    """
    if hasattr(time, "tzset"):  # not available on Windows
        ZoneInfo(settings.CENTER_TIMEZONE)  # fail at startup on a misspelled zone
        os.environ["TZ"] = settings.CENTER_TIMEZONE
        time.tzset()


use_center_timezone()
