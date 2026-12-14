# Enrollment CRM Schemas (issue #43, PR 1: age groups and email templates)
# ============================================

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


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
