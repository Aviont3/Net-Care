# Enrollment CRM Schemas (issue #43: age groups, email templates, leads)
# ============================================

import re
from datetime import date as _date, datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class AgeGroupBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    min_age_months: int = Field(..., ge=0, le=240)
    max_age_months: int = Field(..., ge=1, le=240)
    licensed_capacity: int = Field(..., ge=0, le=1000)
    sort_order: int = 0

    @model_validator(mode="after")
    def check_range(self):
        if self.max_age_months <= self.min_age_months:
            raise ValueError("max_age_months must be greater than min_age_months")
        return self


class AgeGroupCreate(AgeGroupBase):
    pass


class AgeGroupUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    min_age_months: Optional[int] = Field(None, ge=0, le=240)
    max_age_months: Optional[int] = Field(None, ge=1, le=240)
    licensed_capacity: Optional[int] = Field(None, ge=0, le=1000)
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


class AgeGroupResponse(AgeGroupBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AgeGroupCapacity(AgeGroupResponse):
    enrolled_count: int
    held_spots: int = 0  # open or accepted waitlist offers
    open_spots: int


class EmailTemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    name: str
    subject: str
    body: str
    is_active: bool
    placeholders: List[str] = []
    updated_at: datetime


class EmailTemplateUpdate(BaseModel):
    subject: Optional[str] = Field(None, min_length=1, max_length=255)
    body: Optional[str] = Field(None, min_length=1, max_length=10000)
    is_active: Optional[bool] = None


class EmailPreviewResponse(BaseModel):
    subject: str
    body: str


class EmailTestRequest(BaseModel):
    to_email: EmailStr


class EmailTestResponse(BaseModel):
    status: str
    error: Optional[str] = None


# ── Leads and pipeline (PR 2) ─────────────────────────────────

Stage = Literal["inquiry", "tour", "applied", "waitlisted", "offered", "enrolled", "lost"]
ManualStage = Literal["inquiry", "tour", "applied", "waitlisted", "lost"]
Tier = Literal["sibling", "staff", "standard"]
Source = Literal["website", "phone", "walk_in", "referral", "other"]
DAY_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class LeadChildInput(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    birth_date: Optional[_date] = None
    due_date: Optional[_date] = None
    desired_start_date: Optional[_date] = None
    days_needed: List[str] = []

    @model_validator(mode="after")
    def check_child(self):
        if not self.birth_date and not self.due_date:
            raise ValueError("Give a birth date, or a due date for a baby not yet born")
        if self.birth_date and self.birth_date > _date.today():
            raise ValueError("Birth date can't be in the future; use due date instead")
        bad = [d for d in self.days_needed if d not in DAY_CODES]
        if bad:
            raise ValueError(f"Unknown days: {', '.join(bad)}")
        return self


# Names from the public form go into emails we send, so they can't carry a
# link or extra lines. Letters of any language, spaces, and . ' - , ( ) & are fine.
_NOT_A_NAME = re.compile(
    r"[\x00-\x1f<>/\\@:{}\[\]|]|www\."
    r"|(?<!\bst)(?<!\bdr)\.(?<=\w\w\.)\w{2,}|\b\w\.(?:com|co|net|org|io|me|ly|gl|cc|tv)\b",
    re.IGNORECASE,
)


def _plain_name(value: Optional[str]) -> Optional[str]:
    if value and _NOT_A_NAME.search(value):
        raise ValueError("Enter a name only, without links or symbols")
    return value


class PublicInquiryChild(LeadChildInput):
    _names = field_validator("first_name", "last_name")(_plain_name)


class PublicInquiryCreate(BaseModel):
    parent_first_name: str = Field(..., min_length=1, max_length=100)
    parent_last_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    phone: Optional[str] = Field(None, max_length=20)
    preferred_contact: Optional[Literal["email", "phone", "text"]] = None
    heard_about: Optional[str] = Field(None, max_length=255)
    message: Optional[str] = Field(None, max_length=2000)
    has_enrolled_sibling: bool = False
    children: List[PublicInquiryChild] = Field(..., min_length=1, max_length=5)
    # Honeypot: hidden on the form. People leave it empty; bots fill it in.
    website: Optional[str] = None

    _names = field_validator("parent_first_name", "parent_last_name")(_plain_name)


class PublicInquiryResponse(BaseModel):
    message: str


class PublicCenterInfo(BaseModel):
    center_name: str
    center_phone: str
    age_groups: List[str]


class LeadCreate(BaseModel):
    """Staff adding a family by hand, e.g. after a phone call or walk-in."""
    parent_first_name: str = Field(..., min_length=1, max_length=100)
    parent_last_name: str = Field(..., min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=20)
    preferred_contact: Optional[Literal["email", "phone", "text"]] = None
    source: Source = "phone"
    heard_about: Optional[str] = Field(None, max_length=255)
    notes: Optional[str] = Field(None, max_length=5000)
    priority_tier: Tier = "standard"
    children: List[LeadChildInput] = Field(..., min_length=1, max_length=5)
    send_email: bool = False

    @model_validator(mode="after")
    def need_contact(self):
        if not self.email and not self.phone:
            raise ValueError("Give an email or a phone number")
        return self


class LeadUpdate(BaseModel):
    parent_first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    parent_last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=20)
    preferred_contact: Optional[Literal["email", "phone", "text"]] = None
    notes: Optional[str] = Field(None, max_length=5000)
    priority_tier: Optional[Tier] = None
    priority_reason: Optional[str] = Field(None, max_length=255)
    assigned_to: Optional[UUID] = None


class LeadChildUpdate(BaseModel):
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    birth_date: Optional[_date] = None
    due_date: Optional[_date] = None
    desired_start_date: Optional[_date] = None
    days_needed: Optional[List[str]] = None
    age_group_id: Optional[UUID] = None


class StageChange(BaseModel):
    stage: ManualStage
    lost_reason: Optional[str] = Field(None, max_length=255)

    @model_validator(mode="after")
    def need_reason(self):
        if self.stage == "lost" and not (self.lost_reason or "").strip():
            raise ValueError("Say why the family was lost")
        return self


class NoteCreate(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)


class TourSchedule(BaseModel):
    tour_at: datetime


class TourOutcome(BaseModel):
    outcome: Literal["attended", "no_show", "cancelled"]
    note: Optional[str] = Field(None, max_length=2000)


class LeadChildResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    first_name: str
    last_name: Optional[str] = None
    birth_date: Optional[_date] = None
    due_date: Optional[_date] = None
    desired_start_date: Optional[_date] = None
    days_needed: List[str] = []
    age_group_id: Optional[UUID] = None
    age_group_name: Optional[str] = None
    converted_child_id: Optional[UUID] = None


class LeadEventResponse(BaseModel):
    id: UUID
    type: str
    detail: Optional[str] = None
    actor_name: Optional[str] = None
    created_at: datetime


class LeadResponse(BaseModel):
    id: UUID
    parent_first_name: str
    parent_last_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    preferred_contact: Optional[str] = None
    source: str
    heard_about: Optional[str] = None
    message: Optional[str] = None
    notes: Optional[str] = None
    stage: str
    stage_changed_at: datetime
    days_in_stage: int
    priority_tier: str
    waitlist_added_at: Optional[datetime] = None
    lost_reason: Optional[str] = None
    tour_at: Optional[datetime] = None
    tour_outcome: Optional[str] = None
    assigned_to: Optional[UUID] = None
    created_at: datetime
    children: List[LeadChildResponse] = []


class OfferResponse(BaseModel):
    id: UUID
    lead_id: UUID
    lead_child_id: UUID
    child_first_name: str
    parent_name: str
    age_group_id: UUID
    age_group_name: str
    start_date: _date
    expires_at: datetime
    status: str
    responded_at: Optional[datetime] = None
    response_note: Optional[str] = None
    note: Optional[str] = None
    made_by_name: Optional[str] = None
    created_at: datetime


class LeadDetailResponse(LeadResponse):
    events: List[LeadEventResponse] = []
    offers: List[OfferResponse] = []
    status_link: str  # the parent's private status page, for staff to resend


class TourReminderRun(BaseModel):
    sent: int


# ── Waitlist and offers (PR 3) ────────────────────────────────

class WaitlistEntryResponse(BaseModel):
    position: int
    lead_id: UUID
    lead_child_id: UUID
    child_first_name: str
    child_last_name: Optional[str] = None
    birth_date: Optional[_date] = None
    due_date: Optional[_date] = None
    desired_start_date: Optional[_date] = None
    days_needed: List[str] = []
    parent_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    priority_tier: str
    waitlist_added_at: Optional[datetime] = None
    last_checkin_sent_at: Optional[datetime] = None
    interest_confirmed_at: Optional[datetime] = None


class WaitlistGroupResponse(BaseModel):
    age_group_id: Optional[UUID] = None
    age_group_name: str
    licensed_capacity: Optional[int] = None
    enrolled_count: Optional[int] = None
    held_spots: Optional[int] = None
    open_spots: Optional[int] = None
    entries: List[WaitlistEntryResponse] = []


class OfferCreate(BaseModel):
    lead_id: UUID
    lead_child_id: UUID
    start_date: _date
    respond_days: int = Field(3, ge=1, le=14)
    note: Optional[str] = Field(None, max_length=2000)
    skip_reason: Optional[str] = Field(None, max_length=255)


class OfferRespond(BaseModel):
    action: Literal["accept", "decline"]
    keep_on_waitlist: bool = True
    note: Optional[str] = Field(None, max_length=255)


class OfferWithdraw(BaseModel):
    reason: str = Field(..., min_length=1, max_length=255)


class DailyJobRun(BaseModel):
    offers_expired: int
    expiring_reminders: int
    waitlist_checkins: int
    tour_reminders: int


# Parent status page (public, reached by the secret link in emails)

class StatusChild(BaseModel):
    first_name: str
    age_group_name: Optional[str] = None
    position: Optional[int] = None
    waitlist_size: Optional[int] = None


class StatusOffer(BaseModel):
    child_first_name: str
    age_group_name: str
    start_date: _date
    expires_at: datetime
    expires_label: str
    status: str


class WaitlistStatus(BaseModel):
    center_name: str
    center_phone: str
    parent_first_name: str
    stage: str
    stage_label: str
    children: List[StatusChild] = []
    offer: Optional[StatusOffer] = None
    interest_confirmed_at: Optional[datetime] = None
    can_confirm: bool = False
    can_withdraw: bool = False


class StatusOfferAnswer(BaseModel):
    action: Literal["accept", "decline"]
    keep_on_waitlist: bool = True


class StatusWithdraw(BaseModel):
    reason: Optional[str] = Field(None, max_length=200)
