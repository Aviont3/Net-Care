# Activity Preset Schemas (quick-log buttons, issue #35)
# ============================================

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_ACTIVITY_TYPES = ("meal", "nap", "diaper", "play", "learning", "outdoor")


class ActivityPresetBase(BaseModel):
    label: str = Field(..., min_length=1, max_length=100)
    activity_type: str
    activity_name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    duration_minutes: Optional[int] = Field(None, ge=0, le=1440)
    sort_order: int = 0

    @field_validator("activity_type")
    @classmethod
    def check_type(cls, v: str) -> str:
        if v not in VALID_ACTIVITY_TYPES:
            raise ValueError(f"activity_type must be one of: {', '.join(VALID_ACTIVITY_TYPES)}")
        return v


class ActivityPresetCreate(ActivityPresetBase):
    pass


class ActivityPresetUpdate(BaseModel):
    label: Optional[str] = Field(None, min_length=1, max_length=100)
    activity_type: Optional[str] = None
    activity_name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    duration_minutes: Optional[int] = Field(None, ge=0, le=1440)
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None

    @field_validator("activity_type")
    @classmethod
    def check_type(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_ACTIVITY_TYPES:
            raise ValueError(f"activity_type must be one of: {', '.join(VALID_ACTIVITY_TYPES)}")
        return v


class ActivityPresetResponse(ActivityPresetBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    is_active: bool
    created_at: datetime
