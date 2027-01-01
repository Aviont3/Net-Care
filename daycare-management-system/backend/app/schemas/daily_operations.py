# Daily Operations Schemas
# ============================================

from datetime import date, datetime, time
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field, field_validator, model_validator


# ============================================
# ATTENDANCE SCHEMAS
# ============================================

class AttendanceBase(BaseModel):
    """Base attendance schema"""
    child_id: UUID
    attendance_date: date
    check_in_time: time
    check_in_by_name: str
    check_in_signature_url: Optional[str] = None
    check_out_time: Optional[time] = None
    check_out_by_name: Optional[str] = None
    check_out_signature_url: Optional[str] = None
    is_late_pickup: bool = False
    late_pickup_minutes: int = 0
    notes: Optional[str] = None
    pickup_pass_id: Optional[UUID] = None
    pickup_id_check: Optional[str] = None
    pickup_left_by: Optional[str] = None
    pickup_override_reason: Optional[str] = None
    has_pickup_initials: bool = False


class AttendanceCreate(BaseModel):
    """Schema for creating attendance (check-in)"""
    child_id: UUID
    check_in_time: time
    check_in_by_name: str
    check_in_signature_url: Optional[str] = None
    notes: Optional[str] = None
    initials_method: Optional[str] = None
    initials_strokes: Optional[list] = None
    initials_text: Optional[str] = Field(None, max_length=12)


class AttendanceCheckOut(BaseModel):
    """Schema for checking out a child"""
    check_out_time: time
    check_out_by_name: str
    check_out_signature_url: Optional[str] = None
    notes: Optional[str] = None
    # For anyone who isn't a guardian with pickup rights (app/services/pickup.py)
    pickup_pass_id: Optional[UUID] = None
    pickup_id_check: Optional[str] = None
    pickup_left_by: Optional[str] = None
    override_reason: Optional[str] = Field(None, max_length=500)
    override_password: Optional[str] = Field(None, max_length=255)
    # Pickup initials. Optional while REQUIRE_PICKUP_INITIALS is off.
    guardian_id: Optional[UUID] = None
    initials_method: Optional[str] = None  # drawn or typed
    initials_strokes: Optional[list] = None
    initials_text: Optional[str] = Field(None, max_length=12)
    initials_override_reason: Optional[str] = Field(None, max_length=40)
    initials_override_note: Optional[str] = Field(None, max_length=500)
    initials_override_password: Optional[str] = Field(None, max_length=255)
    source: Optional[str] = Field(None, max_length=30)
    device_id: Optional[str] = Field(None, max_length=64)
    device_label: Optional[str] = Field(None, max_length=80)


class AttendanceResponse(AttendanceBase):
    """Schema for attendance response"""
    id: UUID
    recorded_by: UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============================================
# ACTIVITY SCHEMAS
# ============================================

class ActivityBase(BaseModel):
    """Base activity schema"""
    child_id: UUID
    activity_date: date
    activity_time: datetime
    activity_type: str  # meal, nap, diaper, play, learning, outdoor
    meal_type: Optional[str] = None  # breakfast, lunch, supper, snack — only set when activity_type="meal"
    activity_name: str
    description: Optional[str] = None
    mood: Optional[str] = None  # happy, sad, energetic, tired, cranky, neutral
    duration_minutes: Optional[int] = None
    notes: Optional[str] = None
    photo_url: Optional[str] = None
    food_components: Optional[dict] = None  # CACFP component dict, only for meal activities
    cacfp_compliant: Optional[bool] = None  # Auto-set by validator on create
    compliance_notes: Optional[str] = None  # Populated when cacfp_compliant=False


class ActivityCreate(ActivityBase):
    """Schema for creating an activity. Date/time default to now if not provided."""
    activity_date: Optional[date] = None
    activity_time: Optional[datetime] = None
    meal_type: Optional[str] = None  # breakfast, lunch, supper, snack
    food_components: Optional[dict] = None
    cacfp_compliant: Optional[bool] = None
    compliance_notes: Optional[str] = None

    @model_validator(mode="after")
    def set_defaults(self):
        if self.activity_date is None:
            self.activity_date = date.today()
        if self.activity_time is None:
            self.activity_time = datetime.now()
        return self


class ActivityUpdate(BaseModel):
    """Schema for updating an activity"""
    activity_type: Optional[str] = None
    activity_name: Optional[str] = None
    description: Optional[str] = None
    mood: Optional[str] = None
    duration_minutes: Optional[int] = None
    notes: Optional[str] = None
    photo_url: Optional[str] = None


class ActivityResponse(ActivityBase):
    """Schema for activity response"""
    id: UUID
    logged_by: UUID
    created_at: datetime

    @field_validator("photo_url", mode="after")
    @classmethod
    def sign_photo(cls, v):
        # Staff see the original through a 15-minute signed link (#28).
        from app.services.media import signed_url
        return signed_url(v)

    class Config:
        from_attributes = True


# ============================================
# PHOTO SCHEMAS
# ============================================

class PhotoBase(BaseModel):
    """Base photo schema"""
    photo_url: str
    photo_date: date
    photo_time: datetime
    caption: Optional[str] = None


class PhotoCreate(PhotoBase):
    """Schema for creating a photo"""
    child_ids: Optional[list[UUID]] = []  # List of children in the photo


class PhotoUpdate(BaseModel):
    """Schema for updating a photo"""
    caption: Optional[str] = None


class PhotoResponse(PhotoBase):
    """Schema for photo response"""
    id: UUID
    uploaded_by: UUID
    created_at: datetime

    class Config:
        from_attributes = True


# ============================================
# CHILD PHOTO SCHEMAS
# ============================================

class ChildPhotoBase(BaseModel):
    """Base child photo schema"""
    photo_id: UUID
    child_id: UUID


class ChildPhotoCreate(ChildPhotoBase):
    """Schema for creating a child photo association"""
    pass


class ChildPhotoResponse(ChildPhotoBase):
    """Schema for child photo response"""
    id: UUID
    created_at: datetime

    class Config:
        from_attributes = True
