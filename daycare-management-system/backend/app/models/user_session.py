# Sign-in sessions
# ============================================

from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID

from app.models.base import BaseModel


class UserSession(BaseModel):
    """
    One row per sign-in. Holds the id of the only refresh token that may be
    used next, so a copied token stops working once either holder uses it.
    See app/services/sessions.py.
    """
    __tablename__ = "user_sessions"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    current_token_id = Column(String(64), nullable=False)
    previous_token_id = Column(String(64))
    rotated_at = Column(DateTime)
    expires_at = Column(DateTime, nullable=False, index=True)
    ended_at = Column(DateTime)
