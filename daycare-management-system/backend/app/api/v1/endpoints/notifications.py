# Push Notification Settings (#38)
# ============================================
# The same endpoints are mounted twice: /parent/notifications for parents and
# /notifications for staff. Every call acts only on the signed-in person's own
# devices and preferences.

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.database import get_db
from app.models.user import User
from app.services import push


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(..., min_length=1, max_length=255)
    auth: str = Field(..., min_length=1, max_length=255)


class SubscriptionIn(BaseModel):
    endpoint: str = Field(..., min_length=10, max_length=2048)
    keys: SubscriptionKeys


class EndpointIn(BaseModel):
    endpoint: str = Field(..., min_length=10, max_length=2048)


class PreferencesIn(BaseModel):
    checkin: Optional[bool] = None
    incidents: Optional[bool] = None
    messages: Optional[bool] = None
    alerts: Optional[bool] = None
    daily_updates: Optional[bool] = None
    absences: Optional[bool] = None


def _status(db: Session, user: User) -> dict:
    prefs = push.get_preferences(db, user)
    return {
        "enabled": push.enabled(),
        "public_key": settings.VAPID_PUBLIC_KEY if push.enabled() else None,
        "devices": push.device_count(db, user),
        "preferences": prefs,
        "categories": [{"key": c, "label": push.CATEGORY_LABELS[c]} for c in prefs],
    }


def build_router() -> APIRouter:
    router = APIRouter()

    @router.get("")
    async def notification_status(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        """Whether push is available, the public key to subscribe with, and this person's choices."""
        return _status(db, current_user)

    @router.put("/preferences")
    async def update_preferences(
        body: PreferencesIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
    ):
        push.set_preferences(db, current_user, body.model_dump(exclude_none=True))
        return _status(db, current_user)

    @router.post("/subscriptions", status_code=status.HTTP_201_CREATED)
    async def subscribe(
        body: SubscriptionIn, request: Request,
        db: Session = Depends(get_db), current_user: User = Depends(get_current_user),
    ):
        """Register this device for pushes."""
        if not push.enabled():
            raise HTTPException(status_code=409, detail="Push notifications are not set up on this server yet")
        if not push.endpoint_allowed(body.endpoint):
            raise HTTPException(status_code=422, detail="That push service is not supported")
        push.save_subscription(db, current_user, body.endpoint, body.keys.p256dh, body.keys.auth,
                               request.headers.get("user-agent", ""))
        return _status(db, current_user)

    @router.post("/subscriptions/remove")
    async def unsubscribe(body: EndpointIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        """Stop pushes to this device (also called on sign-out)."""
        push.remove_subscription(db, current_user, body.endpoint)
        return _status(db, current_user)

    @router.post("/test")
    async def send_test(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        """Send a test notification to this person's devices right away."""
        if not push.enabled():
            raise HTTPException(status_code=409, detail="Push notifications are not set up on this server yet")
        reached = push.send_to_user(db, current_user.id, {
            "title": "Notifications are on", "body": "This is how updates from the center will look.",
            "url": "/parent" if current_user.role == "parent" else "/dashboard", "tag": "test",
        })
        if not reached:
            raise HTTPException(status_code=409, detail="No device received it. Turn notifications off and on again on this device.")
        return {"devices": reached}

    return router


parent_router = build_router()
staff_router = build_router()
