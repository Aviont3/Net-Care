# Main API Router
# ============================================

from fastapi import APIRouter
from app.api.v1.endpoints import (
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
    parent_portal,
    enrollment,
    calendar,
    cacfp,
    checkin_codes,
    billing,
    parent_billing,
)

api_router = APIRouter()

# Include all endpoint routers
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(children.router, prefix="/children", tags=["Children"])
api_router.include_router(parents.router, prefix="/parents", tags=["Parents"])
api_router.include_router(attendance.router, prefix="/attendance", tags=["Attendance"])
api_router.include_router(activities.router, prefix="/activities", tags=["Activities"])
api_router.include_router(activity_presets.router, prefix="/activity-presets", tags=["Activity Presets"])
api_router.include_router(emergency_contacts.router, prefix="/emergency-contacts", tags=["Emergency Contacts"])
api_router.include_router(authorized_pickup.router, prefix="/authorized-pickup", tags=["Authorized Pickup"])
api_router.include_router(compliance.router, prefix="/compliance", tags=["DCFS Compliance"])
api_router.include_router(incidents.router, prefix="/incidents", tags=["Incident Reports"])
api_router.include_router(medications.router, prefix="/medications", tags=["Medications"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["Dashboard"])
api_router.include_router(reports.router, prefix="/reports", tags=["Daily Reports"])
api_router.include_router(parent_portal.router, prefix="/parent", tags=["Parent Portal"])
api_router.include_router(enrollment.router, prefix="/enrollment", tags=["Enrollment"])
api_router.include_router(calendar.router, prefix="/calendar", tags=["Calendar"])
api_router.include_router(cacfp.router, prefix="/cacfp", tags=["CACFP"])
api_router.include_router(checkin_codes.router, prefix="/checkin-codes", tags=["QR Check-in"])
api_router.include_router(billing.router, prefix="/billing", tags=["Billing"])
api_router.include_router(parent_billing.router, prefix="/parent/billing", tags=["Parent Billing"])
