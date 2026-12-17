# Parent alerts / announcements (#39)
# ============================================
# Admins post alerts (closures, events, reminders, emergencies) that show in
# the parent portal and can also be emailed. Staff can read them.

from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.communication import Announcement, AnnouncementRead
from app.models.user import User
from app.services import push
from app.services.family_comms import (
    ANNOUNCEMENT_CATEGORIES, ANNOUNCEMENT_PRIORITIES, announcement_recipients, email_announcement,
)

router = APIRouter()


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")


class AnnouncementIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1, max_length=5000)
    category: str = "general"
    priority: str = "normal"
    announcement_date: Optional[date] = None  # when it starts showing; default today
    expires_on: Optional[date] = None
    send_email: bool = False

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if v not in ANNOUNCEMENT_CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(ANNOUNCEMENT_CATEGORIES)}")
        return v

    @field_validator("priority")
    @classmethod
    def _prio(cls, v):
        if v not in ANNOUNCEMENT_PRIORITIES:
            raise ValueError(f"priority must be one of {', '.join(ANNOUNCEMENT_PRIORITIES)}")
        return v


class AnnouncementUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    content: Optional[str] = Field(None, min_length=1, max_length=5000)
    category: Optional[str] = None
    priority: Optional[str] = None
    expires_on: Optional[date] = None
    is_active: Optional[bool] = None


def _dict(a: Announcement, reads: int = 0) -> dict:
    return {
        "id": str(a.id),
        "title": a.title,
        "content": a.content,
        "category": a.category,
        "priority": a.priority,
        "announcement_date": a.announcement_date.isoformat(),
        "expires_on": a.expires_on.isoformat() if a.expires_on else None,
        "is_active": a.is_active,
        "event_id": str(a.event_id) if a.event_id else None,
        "emailed_at": a.emailed_at.isoformat() if a.emailed_at else None,
        "email_count": a.email_count or 0,
        "read_count": reads,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/")
async def list_announcements(
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Announcement)
    if not include_inactive:
        q = q.filter(Announcement.is_active == True)  # noqa: E712
    rows = q.order_by(Announcement.announcement_date.desc(), Announcement.created_at.desc()).limit(200).all()
    counts = dict(
        db.query(AnnouncementRead.announcement_id, func.count(AnnouncementRead.id))
        .group_by(AnnouncementRead.announcement_id).all()
    )
    return {
        "recipient_count": len(announcement_recipients(db)),
        "announcements": [_dict(a, counts.get(a.id, 0)) for a in rows],
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_announcement(
    body: AnnouncementIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    start = body.announcement_date or date.today()
    if body.expires_on and body.expires_on < start:
        raise HTTPException(status_code=422, detail="expires_on must be on or after the start date")
    a = Announcement(
        title=body.title, content=body.content, category=body.category, priority=body.priority,
        announcement_date=start, expires_on=body.expires_on, created_by=current_user.id,
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    push.center_alert(db, a)  # a future-dated alert goes out at 7 AM on its start day
    db.refresh(a)
    if body.send_email:
        email_announcement(db, a)
        db.refresh(a)
    return _dict(a)


@router.post("/{announcement_id}/email")
async def email_existing(
    announcement_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Email an alert that was posted in-app only."""
    _require_admin(current_user)
    a = db.get(Announcement, announcement_id)
    if a is None or not a.is_active:
        raise HTTPException(status_code=404, detail="Announcement not found")
    if a.emailed_at is not None:
        raise HTTPException(status_code=409, detail="This alert was already emailed")
    email_announcement(db, a)
    db.refresh(a)
    return _dict(a)


@router.put("/{announcement_id}")
async def update_announcement(
    announcement_id: UUID,
    body: AnnouncementUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    a = db.get(Announcement, announcement_id)
    if a is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    data = body.model_dump(exclude_unset=True)
    if "category" in data and data["category"] not in ANNOUNCEMENT_CATEGORIES:
        raise HTTPException(status_code=422, detail="Unknown category")
    if "priority" in data and data["priority"] not in ANNOUNCEMENT_PRIORITIES:
        raise HTTPException(status_code=422, detail="Unknown priority")
    for k, v in data.items():
        setattr(a, k, v)
    db.commit()
    db.refresh(a)
    return _dict(a)


@router.delete("/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_announcement(
    announcement_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stop showing an alert to parents (kept for the record)."""
    _require_admin(current_user)
    a = db.get(Announcement, announcement_id)
    if a is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    a.is_active = False
    db.commit()
