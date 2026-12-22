# FastAPI Dependencies
# ============================================
# There is one sign-in check: app/core/security.py. This module used to hold a
# second copy that skipped the revoked-session check; it now only re-exports.

from fastapi import Depends, HTTPException, status

from app.core.security import get_current_user, require_staff as get_current_staff_or_admin
from app.models.user import User

__all__ = ["get_current_user", "get_current_admin_user", "get_current_staff_or_admin"]


async def get_current_admin_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions. Admin access required.",
        )
    return current_user
