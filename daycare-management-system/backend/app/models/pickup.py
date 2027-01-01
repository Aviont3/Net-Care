# Pickup Approval Models
# ============================================

from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.models.base import BaseModel


class PickupPass(BaseModel):
    """
    A parent's signed permission for someone else to take one child home.

    One row per child. A parent who signs for two siblings at once creates two
    rows that share a batch_id and a pickup_code.

      requested - the front desk asked; no parent has signed yet
      approved  - a parent signed; usable from start_date through end_date
      declined  - a parent said no
      cancelled - the signer or the center took it back

    Rows are kept: together with the attendance row they are the written
    authorization and release record (89 Ill. Adm. Code 406.12).
    """
    __tablename__ = "pickup_passes"

    batch_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    child_id = Column(UUID(as_uuid=True), ForeignKey("children.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, index=True)

    person_name = Column(String(255), nullable=False)
    person_relationship = Column(String(100))
    person_phone = Column(String(20))
    # regular: at least once a week. occasional: contingency list. Existing rows stay occasional.
    pickup_frequency = Column(String(20), nullable=False, default="occasional", server_default="occasional")
    note = Column(Text)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False, index=True)
    pickup_code = Column(String(6), index=True)  # given to the person by the parent; set when signed

    requested_by = Column(UUID(as_uuid=True), ForeignKey("users.id"))  # staff, for front-desk requests
    signed_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"))
    signed_by_parent_id = Column(UUID(as_uuid=True), ForeignKey("parents.id"))
    signed_name = Column(String(255))
    signature_strokes = Column(JSON)  # [[[x, y], ...], ...] with 0..1 coordinates; null when typed
    signed_at = Column(DateTime)
    ended_at = Column(DateTime)       # when it was declined or cancelled

    child = relationship("Child")

    def __repr__(self):
        return f"<PickupPass child_id={self.child_id} {self.status}>"
