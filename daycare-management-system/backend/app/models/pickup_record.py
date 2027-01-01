"""Pickup initials recorded at check-out, and later at check-in if enabled."""

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import BaseModel


class AttendanceAcknowledgment(BaseModel):
    """
    One acknowledgment per attendance event. Initials never grant permission;
    authorize_release still decides whether the child may leave.
    Drawings stay on this row and are not copied into attendance signature URLs.
    """
    __tablename__ = "attendance_acknowledgments"
    __table_args__ = (
        UniqueConstraint("attendance_id", "event", name="uq_ack_attendance_event"),
    )

    attendance_id = Column(
        UUID(as_uuid=True),
        ForeignKey("attendance.id", name="fk_ack_attendance", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=False, index=True)
    event = Column(String(20), nullable=False)  # check_out, check_in
    method = Column(String(20), nullable=False)  # drawn, typed, override
    strokes = Column(JSON)
    typed_initials = Column(String(12))
    person_name = Column(String(255), nullable=False)
    person_relationship = Column(String(100))
    guardian_id = Column(UUID(as_uuid=True), ForeignKey("parents.id"))
    pickup_pass_id = Column(UUID(as_uuid=True), ForeignKey("pickup_passes.id"))
    authorization = Column(String(20), nullable=False)  # guardian, pass, paper
    id_check = Column(String(20))
    left_by = Column(String(20))
    staff_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    staff_name = Column(String(255), nullable=False)
    recorded_at = Column(DateTime, nullable=False)
    source = Column(String(30))  # kiosk, kiosk_qr, staff_attendance
    device_id = Column(String(64))
    device_label = Column(String(80))
    user_agent = Column(String(255))
    override_reason = Column(String(40))
    override_note = Column(Text)
    override_staff_id = Column(UUID(as_uuid=True), ForeignKey("users.id"))
    statement_version = Column(String(20), nullable=False, default="v1")
    group_id = Column(UUID(as_uuid=True), index=True)


class PickupSettings(BaseModel):
    """Director switches for pickup initials. Check-in initials start off."""
    __tablename__ = "pickup_settings"

    require_checkin_initials = Column(Boolean, nullable=False, default=False)
