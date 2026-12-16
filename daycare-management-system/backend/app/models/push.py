# Push Notification Models (#38)
# ============================================
# Web Push (VAPID) for the installable app. A device that opts in stores one
# PushSubscription. Pushes are queued in PushNotification and sent by a small
# loop in the API process, so a feed entry can wait out the parent feed delay
# (#27) and a slow push service never slows down check-in.

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Index
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import BaseModel


class PushSubscription(BaseModel):
    """One browser or installed app that agreed to receive pushes."""
    __tablename__ = "push_subscriptions"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    endpoint = Column(String(2048), nullable=False, unique=True)
    p256dh = Column(String(255), nullable=False)
    auth = Column(String(255), nullable=False)
    user_agent = Column(String(255))
    is_active = Column(Boolean, default=True, nullable=False)
    failure_count = Column(Integer, default=0, nullable=False)
    last_success_at = Column(DateTime)


class NotificationPreference(BaseModel):
    """
    Which kinds of push a person wants. One row per user, created on first
    change; with no row every category is on.
    Parents: checkin, incidents, messages, alerts, daily_updates.
    Staff: messages, absences.
    """
    __tablename__ = "notification_preferences"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    checkin = Column(Boolean, default=True, nullable=False)
    incidents = Column(Boolean, default=True, nullable=False)
    messages = Column(Boolean, default=True, nullable=False)
    alerts = Column(Boolean, default=True, nullable=False)
    daily_updates = Column(Boolean, default=True, nullable=False)
    absences = Column(Boolean, default=True, nullable=False)


class PushNotification(BaseModel):
    """A queued push for one person. Sent rows are deleted after a week."""
    __tablename__ = "push_notifications"
    __table_args__ = (Index("ix_push_notifications_status_send_after", "status", "send_after"),)

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(30), nullable=False)
    title = Column(String(120), nullable=False)
    body = Column(String(255), nullable=False, default="")
    url = Column(String(255), nullable=False, default="/")
    tag = Column(String(100))
    # Child the push is about: checked again right before sending, so a guardian
    # whose access was revoked in the meantime gets nothing.
    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id", ondelete="CASCADE"), nullable=True)
    # Record the push is about (activity, incident...). A deleted activity is not announced.
    source_type = Column(String(30))
    source_id = Column(UUID(as_uuid=True))
    send_after = Column(DateTime, nullable=False)
    status = Column(String(20), nullable=False, default="pending")  # pending, sending, sent, skipped, failed
    attempts = Column(Integer, default=0, nullable=False)
    sent_at = Column(DateTime)
