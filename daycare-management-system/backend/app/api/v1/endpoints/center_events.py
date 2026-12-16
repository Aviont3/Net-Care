# Center calendar events (#39): holidays, closures, field trips, events
# ============================================
# Staff read; admins create, edit and remove. Parents read them through
# /parent/calendar. Creating an event can also send a parent alert.

from datetime import date, time
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.communication import Announcement, CenterEvent
from app.models.user import User
from app.services import push
from app.services.family_comms import EVENT_TYPES, email_announcement, event_dict, events_between

router = APIRouter()


def require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")


class EventIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=5000)
    event_type: str
    start_date: date
    end_date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    location: Optional[str] = Field(None, max_length=255)

    @field_validator("event_type")
    @classmethod
    def _type(cls, v):
        if v not in EVENT_TYPES:
            raise ValueError(f"event_type must be one of {', '.join(EVENT_TYPES)}")
        return v

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date is None:
            self.end_date = self.start_date
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("An event can last at most one year")
        if self.event_type == "early_closure" and self.end_time is None:
            raise ValueError("An early closure needs the closing time (end_time)")
        return self


class EventCreate(EventIn):
    notify_parents: bool = False   # also post an alert to parents
    send_email: bool = False       # and email it


class EventUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=5000)
    event_type: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    location: Optional[str] = Field(None, max_length=255)


def _alert_text(ev: CenterEvent) -> str:
    when = ev.start_date.strftime("%A, %B %-d")
    if ev.end_date != ev.start_date:
        when += " through " + ev.end_date.strftime("%A, %B %-d")
    if ev.event_type in ("holiday", "closure"):
        text = f"We will be closed {when}."
    elif ev.event_type == "early_closure":
        text = f"We will close early at {ev.end_time.strftime('%-I:%M %p')} on {when}."
    else:
        text = f"{ev.title} is on {when}."
        if ev.start_time:
            text += f" Starts at {ev.start_time.strftime('%-I:%M %p')}."
    if ev.location:
        text += f" Location: {ev.location}."
    if ev.description:
        text += f"\n\n{ev.description}"
    return text


@router.get("/")
async def list_events(
    start: date = Query(...),
    end: date = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if end < start or (end - start).days > 400:
        raise HTTPException(status_code=422, detail="Pick a range of at most 400 days")
    return [event_dict(e) for e in events_between(db, start, end)]


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_event(
    body: EventCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    data = body.model_dump(exclude={"notify_parents", "send_email"})
    ev = CenterEvent(**data, created_by=current_user.id)
    db.add(ev)
    db.commit()
    db.refresh(ev)
    out = event_dict(ev)
    if body.notify_parents:
        ann = Announcement(
            title=ev.title,
            content=_alert_text(ev),
            announcement_date=date.today(),
            priority="high" if ev.event_type in ("holiday", "closure", "early_closure") else "normal",
            category="closure" if ev.event_type in ("holiday", "closure", "early_closure") else "event",
            expires_on=ev.end_date,
            event_id=ev.id,
            created_by=current_user.id,
        )
        db.add(ann)
        db.commit()
        db.refresh(ann)
        out["announcement_id"] = str(ann.id)
        push.center_alert(db, ann)
        db.refresh(ann)
        if body.send_email:
            out["emailed"] = email_announcement(db, ann)
    return out


@router.put("/{event_id}")
async def update_event(
    event_id: UUID,
    body: EventUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    ev = db.get(CenterEvent, event_id)
    if ev is None or not ev.is_active:
        raise HTTPException(status_code=404, detail="Event not found")
    merged = {**{k: getattr(ev, k) for k in EventIn.model_fields}, **body.model_dump(exclude_unset=True)}
    try:
        checked = EventIn(**merged)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    for k, v in checked.model_dump().items():
        setattr(ev, k, v)
    db.commit()
    db.refresh(ev)
    return event_dict(ev)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(
    event_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_admin(current_user)
    ev = db.get(CenterEvent, event_id)
    if ev is None or not ev.is_active:
        raise HTTPException(status_code=404, detail="Event not found")
    ev.is_active = False
    # Its alert stops showing too.
    for ann in db.query(Announcement).filter(Announcement.event_id == ev.id).all():
        ann.is_active = False
    db.commit()
