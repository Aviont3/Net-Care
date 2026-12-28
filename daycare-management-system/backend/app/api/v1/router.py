# Main API Router
# ============================================

from fastapi import APIRouter, Depends
from app.core.security import require_staff, require_parent
from app.api.v1.endpoints import (
    account_access,
    auth,
    children,
    parents,
    attendance,
    activities,
    activity_presets,
    emergency_contacts,
    authorized_pickup,
    compliance,
    incidents,
    medications,
    dashboard,
    reports,
    report_center,
    parent_portal,
    enrollment,
    calendar,
    cacfp,
    data_export,
    family_import,
    licensing,
    custody,
    audit,
    media,
    checkin_codes,
    age_groups,
    email_templates,
    billing,
    parent_billing,
    payment_webhooks,
    provider_plan,
    leads,
    public,
    waitlist,
    center_events,
    absences,
    announcements,
    messages,
    parent_comms,
    notifications,
    pickup_passes,
)

api_router = APIRouter()

# Staff-only by default: every router below except /auth and /parent rejects
# parent tokens with 403. Parents read their own children's data only through
# the /parent portal, which scopes every query to their linked children.
STAFF_ONLY = [Depends(require_staff)]
PARENT_ONLY = [Depends(require_parent)]

# Include all endpoint routers
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
# Public: forgotten passwords. Never says whether an account exists.
api_router.include_router(account_access.public_router, prefix="/auth", tags=["Authentication"])
# Admin only, checked in each handler: staff accounts and links that open an account.
api_router.include_router(account_access.admin_router, prefix="/accounts", tags=["Accounts"], dependencies=STAFF_ONLY)
api_router.include_router(children.router, prefix="/children", tags=["Children"], dependencies=STAFF_ONLY)
api_router.include_router(parents.router, prefix="/parents", tags=["Parents"], dependencies=STAFF_ONLY)
api_router.include_router(attendance.router, prefix="/attendance", tags=["Attendance"], dependencies=STAFF_ONLY)
api_router.include_router(activities.router, prefix="/activities", tags=["Activities"], dependencies=STAFF_ONLY)
api_router.include_router(activity_presets.router, prefix="/activity-presets", tags=["Activity Presets"], dependencies=STAFF_ONLY)
api_router.include_router(emergency_contacts.router, prefix="/emergency-contacts", tags=["Emergency Contacts"], dependencies=STAFF_ONLY)
api_router.include_router(authorized_pickup.router, prefix="/authorized-pickup", tags=["Authorized Pickup"], dependencies=STAFF_ONLY)
api_router.include_router(compliance.router, prefix="/compliance", tags=["DCFS Compliance"], dependencies=STAFF_ONLY)
api_router.include_router(incidents.router, prefix="/incidents", tags=["Incident Reports"], dependencies=STAFF_ONLY)
api_router.include_router(medications.router, prefix="/medications", tags=["Medications"], dependencies=STAFF_ONLY)
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["Dashboard"], dependencies=STAFF_ONLY)
api_router.include_router(reports.router, prefix="/reports", tags=["Daily Reports"], dependencies=STAFF_ONLY)
# Reports hub (attendance, enrollment, meals, health & safety; billing is admin-only in the handler).
api_router.include_router(report_center.router, prefix="/report-center", tags=["Reports"], dependencies=STAFF_ONLY)
api_router.include_router(parent_portal.router, prefix="/parent", tags=["Parent Portal"], dependencies=PARENT_ONLY)
api_router.include_router(parent_comms.router, prefix="/parent", tags=["Parent Portal"], dependencies=PARENT_ONLY)
# A parent signs for someone else to pick up; the front desk checks it at the door.
api_router.include_router(pickup_passes.parent_router, prefix="/parent/pickup-passes", tags=["Pickup Approvals"], dependencies=PARENT_ONLY)
api_router.include_router(pickup_passes.staff_router, prefix="/pickup-passes", tags=["Pickup Approvals"], dependencies=STAFF_ONLY)
# Push notification settings (#38): each person manages only their own devices.
api_router.include_router(notifications.parent_router, prefix="/parent/notifications", tags=["Notifications"], dependencies=PARENT_ONLY)
api_router.include_router(parent_billing.router, prefix="/parent/billing", tags=["Parent Portal"], dependencies=PARENT_ONLY)
api_router.include_router(enrollment.router, prefix="/enrollment", tags=["Enrollment"], dependencies=STAFF_ONLY)
api_router.include_router(calendar.router, prefix="/calendar", tags=["Calendar"], dependencies=STAFF_ONLY)
api_router.include_router(center_events.router, prefix="/center-events", tags=["Calendar"], dependencies=STAFF_ONLY)
api_router.include_router(absences.router, prefix="/absences", tags=["Absences"], dependencies=STAFF_ONLY)
api_router.include_router(announcements.router, prefix="/announcements", tags=["Parent Messaging"], dependencies=STAFF_ONLY)
api_router.include_router(messages.router, prefix="/messages", tags=["Parent Messaging"], dependencies=STAFF_ONLY)
api_router.include_router(notifications.staff_router, prefix="/notifications", tags=["Notifications"], dependencies=STAFF_ONLY)
api_router.include_router(age_groups.router, prefix="/age-groups", tags=["Enrollment CRM"], dependencies=STAFF_ONLY)
api_router.include_router(email_templates.router, prefix="/email-templates", tags=["Enrollment CRM"], dependencies=STAFF_ONLY)
api_router.include_router(leads.router, prefix="/leads", tags=["Enrollment CRM"], dependencies=STAFF_ONLY)
api_router.include_router(waitlist.router, prefix="/waitlist", tags=["Enrollment CRM"], dependencies=STAFF_ONLY)
# Public, no login: the enrollment inquiry form. Guarded inside the handlers.
api_router.include_router(public.router, prefix="/public", tags=["Public"])
api_router.include_router(cacfp.router, prefix="/cacfp", tags=["CACFP"], dependencies=STAFF_ONLY)
api_router.include_router(data_export.router, prefix="/data-export", tags=["Data Export"], dependencies=STAFF_ONLY)
api_router.include_router(family_import.router, prefix="/imports", tags=["Family Import"], dependencies=STAFF_ONLY)
api_router.include_router(licensing.router, prefix="/licensing", tags=["Licensing"], dependencies=STAFF_ONLY)
api_router.include_router(custody.router, prefix="/custody", tags=["Custody"], dependencies=STAFF_ONLY)
api_router.include_router(audit.router, prefix="/audit", tags=["Access Audit"], dependencies=STAFF_ONLY)
# Public on purpose: a signed, expiring token in the URL is the credential (#28).
api_router.include_router(media.router, prefix="/media", tags=["Media"])
# Mixed router: /me is parent-only, /scan and rotate check staff in the handler.
api_router.include_router(checkin_codes.router, prefix="/checkin-codes", tags=["QR Check-in"])
api_router.include_router(billing.router, prefix="/billing", tags=["Billing"], dependencies=STAFF_ONLY)
# Public: Stripe calls it; every request is checked against the webhook signing secret.
api_router.include_router(provider_plan.router, prefix="/plan", tags=["Net Care Plan"], dependencies=STAFF_ONLY)
api_router.include_router(payment_webhooks.router, prefix="/payment-webhooks", tags=["Billing"])
