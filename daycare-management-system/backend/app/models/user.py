# User/Staff Model
# ============================================

from sqlalchemy import Column, String, Boolean, DateTime, Index
from sqlalchemy.orm import relationship
from app.models.base import BaseModel


class User(BaseModel):
    """
    Staff user accounts with role-based access control.
    """
    __tablename__ = "users"

    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    role = Column(String(20), nullable=False, index=True)  # admin, staff
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    # Tokens issued before this moment (UTC) are rejected: "sign out everywhere".
    # Set on custody changes (#26) and usable by future session rules (#31).
    sessions_valid_after = Column(DateTime, nullable=True)
    # SHA-256 of the latest link for choosing a password, cleared once used.
    reset_token_hash = Column(String(64), unique=True, index=True, nullable=True)
    reset_token_expires_at = Column(DateTime, nullable=True)

    # Relationships
    credentials = relationship("StaffCredential", back_populates="user", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User {self.email}>"