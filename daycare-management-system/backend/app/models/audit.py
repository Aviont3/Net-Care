# Audit Log Model
# ============================================

from sqlalchemy import Boolean, Column, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import BaseModel


class AuditLog(BaseModel):
    """
    Append-only record of sensitive admin actions (custody changes first, #26;
    the general admin audit trail in #31 builds on it). Rows are only ever
    inserted, never updated or deleted, by application code.
    """
    __tablename__ = "audit_log"

    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    action = Column(String(50), nullable=False, index=True)        # e.g. custody_change
    entity_type = Column(String(50), nullable=False, index=True)   # e.g. child_parent
    entity_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=True, index=True)
    old_value = Column(Text)   # JSON string
    new_value = Column(Text)   # JSON string
    reason = Column(Text, nullable=False)

    def __repr__(self):
        return f"<AuditLog {self.action} {self.entity_type}/{self.entity_id}>"


class AccessLog(BaseModel):
    """
    One row per authenticated API request (#31): who, what path, which child,
    and the result. Written by AccessLogMiddleware, read by directors at
    GET /api/v1/audit/access-log, scanned by app/services/access_monitor.py.
    No request bodies or query strings are stored.
    """
    __tablename__ = "access_log"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    role = Column(String(20))
    method = Column(String(10), nullable=False)
    path = Column(String(500), nullable=False)
    status_code = Column(Integer, nullable=False)
    child_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    is_sensitive = Column(Boolean, default=False, nullable=False, index=True)
    ip_address = Column(String(64))
    user_agent = Column(String(255))

    __table_args__ = (
        Index("ix_access_log_user_created", "user_id", "created_at"),
        Index("ix_access_log_created_at", "created_at"),
    )

    def __repr__(self):
        return f"<AccessLog {self.method} {self.path} {self.status_code}>"
