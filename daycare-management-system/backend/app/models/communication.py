# Parent Communication Models
# ============================================

from sqlalchemy import Column, String, Date, Boolean, Text, ForeignKey, DateTime, JSON, Time, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.models.base import BaseModel


class DailyReport(BaseModel):
    """
    AI-generated daily reports sent to parents via email.
    """
    __tablename__ = "daily_reports"
    __table_args__ = (UniqueConstraint("child_id", "report_date", name="uq_daily_reports_child_date"),)

    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=False, index=True)
    report_date = Column(Date, nullable=False, index=True)
    ai_generated_summary = Column(Text)  # GPT-4 generated narrative summary
    custom_notes = Column(Text)  # Staff can add additional notes
    overall_mood = Column(String(50))
    sent_to_parents = Column(Boolean, default=False, nullable=False, index=True)
    sent_at = Column(DateTime)
    activities_summary = Column(JSON)  # Quick stats: meal count, nap duration, etc
    generated_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    # Relationships
    child = relationship("Child", back_populates="daily_reports")
    generator = relationship("User", foreign_keys=[generated_by])
    report_photos = relationship("ReportPhoto", back_populates="report", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<DailyReport for child_id={self.child_id} on {self.report_date}>"


class ReportPhoto(BaseModel):
    """
    Many-to-many: Photos included in daily reports.
    """
    __tablename__ = "report_photos"

    report_id = Column(UUID(as_uuid=True), ForeignKey("daily_reports.id"), nullable=False, index=True)
    photo_id = Column(UUID(as_uuid=True), ForeignKey("photos.id"), nullable=False, index=True)

    # Relationships
    report = relationship("DailyReport", back_populates="report_photos")
    photo = relationship("Photo", back_populates="report_photos")

    def __repr__(self):
        return f"<ReportPhoto report_id={self.report_id} photo_id={self.photo_id}>"


class Announcement(BaseModel):
    """
    Broadcast announcements to all parents (closures, events, etc).
    """
    __tablename__ = "announcements"

    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    announcement_date = Column(Date, nullable=False, index=True)
    priority = Column(String(20), default="normal", nullable=False, index=True)  # low, normal, high, urgent
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    # Parent alerts (#39): what kind of alert, until when it shows, and email delivery.
    category = Column(String(20), default="general", server_default="general", nullable=False)  # general, closure, event, reminder, emergency
    expires_on = Column(Date)  # last day it shows to parents; null = until turned off
    event_id = Column(UUID(as_uuid=True), ForeignKey("center_events.id", ondelete="SET NULL"), nullable=True, index=True)
    emailed_at = Column(DateTime)
    email_count = Column(Integer, default=0, server_default="0", nullable=False)

    # Relationships
    creator = relationship("User", foreign_keys=[created_by])
    reads = relationship("AnnouncementRead", back_populates="announcement", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Announcement {self.title} on {self.announcement_date}>"


class AnnouncementRead(BaseModel):
    """One row per parent account that has seen an announcement (read receipts)."""
    __tablename__ = "announcement_reads"
    __table_args__ = (UniqueConstraint("announcement_id", "user_id", name="uq_announcement_reads_user"),)

    announcement_id = Column(UUID(as_uuid=True), ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    read_at = Column(DateTime, nullable=False)

    announcement = relationship("Announcement", back_populates="reads")


class CenterEvent(BaseModel):
    """
    Center calendar entries parents see: holidays, closures, field trips, events.
    Holidays and closures mark the center closed for those days.
    """
    __tablename__ = "center_events"

    title = Column(String(255), nullable=False)
    description = Column(Text)
    event_type = Column(String(20), nullable=False, index=True)  # holiday, closure, early_closure, field_trip, event
    start_date = Column(Date, nullable=False, index=True)
    end_date = Column(Date, nullable=False, index=True)
    start_time = Column(Time)  # null = all day
    end_time = Column(Time)    # early_closure: the time the center closes
    location = Column(String(255))
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    creator = relationship("User", foreign_keys=[created_by])

    def __repr__(self):
        return f"<CenterEvent {self.event_type} {self.title} {self.start_date}>"


class ChildAbsence(BaseModel):
    """
    A planned absence: a parent says the child won't come (or staff record it
    for them). Covers start_date..end_date inclusive.
    """
    __tablename__ = "child_absences"

    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id", ondelete="CASCADE"), nullable=False, index=True)
    start_date = Column(Date, nullable=False, index=True)
    end_date = Column(Date, nullable=False, index=True)
    reason = Column(String(20), nullable=False)  # sick, vacation, appointment, family, other
    note = Column(Text)
    reported_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    reported_by_role = Column(String(20), nullable=False)  # parent, staff, admin
    status = Column(String(20), default="active", server_default="active", nullable=False, index=True)  # active, cancelled
    cancelled_at = Column(DateTime)
    cancelled_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))

    child = relationship("Child")
    reporter = relationship("User", foreign_keys=[reported_by])

    def __repr__(self):
        return f"<ChildAbsence child_id={self.child_id} {self.start_date}..{self.end_date}>"


class MessageThread(BaseModel):
    """
    A conversation between one family (Parent record) and the center inbox.
    Any staff member can read and reply. Optionally about one child.
    """
    __tablename__ = "message_threads"

    parent_id = Column(UUID(as_uuid=True), ForeignKey("parents.id", ondelete="CASCADE"), nullable=False, index=True)
    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id", ondelete="SET NULL"), nullable=True, index=True)
    subject = Column(String(255), nullable=False)
    status = Column(String(20), default="open", server_default="open", nullable=False, index=True)  # open, closed
    last_message_at = Column(DateTime, nullable=False, index=True)
    staff_unread = Column(Boolean, default=True, server_default="true", nullable=False, index=True)
    parent_unread = Column(Boolean, default=False, server_default="false", nullable=False)

    parent = relationship("Parent")
    child = relationship("Child")
    messages = relationship("Message", back_populates="thread", cascade="all, delete-orphan", order_by="Message.created_at")


class Message(BaseModel):
    __tablename__ = "messages"

    thread_id = Column(UUID(as_uuid=True), ForeignKey("message_threads.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    sender_role = Column(String(20), nullable=False)  # parent, staff, admin
    body = Column(Text, nullable=False)
    read_at = Column(DateTime)  # when the other side first opened it

    thread = relationship("MessageThread", back_populates="messages")
    sender = relationship("User", foreign_keys=[sender_id])
