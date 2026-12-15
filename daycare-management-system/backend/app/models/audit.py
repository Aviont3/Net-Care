# Audit Log Model
# ============================================

from sqlalchemy import Column, ForeignKey, String, Text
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
