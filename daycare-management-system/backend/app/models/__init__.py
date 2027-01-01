# Models Package Initialization
# ============================================

from app.models.base import BaseModel
from app.models.user import User
from app.models.user_session import UserSession
from app.models.audit import AuditLog, AccessLog
from app.models.pickup import PickupPass
from app.models.pickup_record import AttendanceAcknowledgment, PickupSettings

# Children & Family Models
from app.models.child import (
    Child,
    Parent,
    ChildParent,
    EmergencyContact,
    AuthorizedPickup,
)

# DCFS Compliance Models
from app.models.compliance import (
    EnrollmentForm,
    ImmunizationRecord,
    StaffCredential,
)

# Daily Operations Models
from app.models.daily_operations import (
    Attendance,
    Activity,
    ActivityPreset,
    Photo,
    ChildPhoto,
)

# Health & Safety Models
from app.models.health_safety import (
    IncidentReport,
    MedicationAuthorization,
    MedicationLog,
)

# Parent Communication Models
from app.models.communication import (
    DailyReport,
    ReportPhoto,
    Announcement,
    AnnouncementRead,
    CenterEvent,
    ChildAbsence,
    MessageThread,
    Message,
)

# Compliance Monitoring Models
from app.models.compliance_monitoring import ComplianceAlert

# Enrollment CRM Models (#43)
from app.models.enrollment_crm import AgeGroup, EmailTemplate, EmailLog, Lead, LeadChild, LeadEvent, WaitlistOffer
from app.models.provider_plan import ProviderSubscription
# Billing Models (#40)
from app.models.billing import TuitionPlan, Invoice, InvoiceLineItem, BillingSettings, ChildSubsidy, Payment
# Push notifications (#38)
from app.models.push import PushSubscription, NotificationPreference, PushNotification

__all__ = [
    "BaseModel",
    "User",
    "UserSession",
    "AuditLog",
    "PickupPass",
    "AttendanceAcknowledgment",
    "AccessLog",
    # Children & Family
    "Child",
    "Parent",
    "ChildParent",
    "EmergencyContact",
    "AuthorizedPickup",
    # DCFS Compliance
    "EnrollmentForm",
    "ImmunizationRecord",
    "StaffCredential",
    # Daily Operations
    "Attendance",
    "Activity",
    "ActivityPreset",
    "Photo",
    "ChildPhoto",
    # Health & Safety
    "IncidentReport",
    "MedicationAuthorization",
    "MedicationLog",
    # Parent Communication
    "DailyReport",
    "ReportPhoto",
    "Announcement",
    "AnnouncementRead",
    "CenterEvent",
    "ChildAbsence",
    "MessageThread",
    "Message",
    # Compliance Monitoring
    "ComplianceAlert",
    # Enrollment CRM
    "AgeGroup",
    "EmailTemplate",
    "EmailLog",
    # Billing
    "TuitionPlan",
    "Invoice",
    "InvoiceLineItem",
    "BillingSettings",
    "ChildSubsidy",
    "Payment",
    "Lead",
    "LeadChild",
    "LeadEvent",
    "WaitlistOffer",
    # Push notifications
    "PushSubscription",
    "NotificationPreference",
    "PushNotification",
    # Net Care plan (#99)
    "ProviderSubscription",
]