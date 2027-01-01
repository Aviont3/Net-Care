# Pickup Approval Schemas
# ============================================

import math
from datetime import date
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_STROKES = 80
MAX_POINTS = 4000


def _full_name(v: str) -> str:
    v = " ".join(v.split())
    if len(v) < 3 or " " not in v:
        raise ValueError("Enter a first and last name")
    return v


class Signature(BaseModel):
    """Drawn with a finger, or the parent's typed name. Always one of the two."""
    strokes: Optional[List[List[List[float]]]] = Field(None, max_length=MAX_STROKES)
    typed_name: Optional[str] = Field(None, max_length=255)

    @model_validator(mode="after")
    def _one_kind(self):
        if self.typed_name is not None:
            self.typed_name = " ".join(self.typed_name.split())
        if bool(self.strokes) == bool(self.typed_name):
            raise ValueError("Sign with your finger or type your name")
        if self.strokes:
            points = [p for s in self.strokes for p in s]
            if len(points) > MAX_POINTS or any(
                len(p) != 2 or not all(math.isfinite(n) and 0 <= n <= 1 for n in p) for p in points
            ):
                raise ValueError("That signature could not be read. Please sign again.")
            xs = [p[0] for p in points]
            if len(points) < 5 or max(xs) - min(xs) < 0.05:
                raise ValueError("That signature is too small. Please sign again.")
            self.strokes = [[[round(n, 3) for n in p] for p in s] for s in self.strokes if s]
        return self


class PassCreate(BaseModel):
    child_ids: List[UUID] = Field(..., min_length=1, max_length=12)
    person_name: str = Field(..., max_length=255)
    person_relationship: Optional[str] = Field(None, max_length=100)
    person_phone: Optional[str] = Field(None, max_length=20)
    note: Optional[str] = Field(None, max_length=500)
    pickup_frequency: str = Field("occasional", pattern="^(regular|occasional)$")
    start_date: date
    end_date: date
    signature: Signature

    _name = field_validator("person_name")(_full_name)


class SignRequest(BaseModel):
    signature: Signature


class PickupRequest(BaseModel):
    """The front desk asks this child's parents to sign for the person who is here."""
    child_id: UUID
    person_name: str = Field(..., max_length=255)
    person_relationship: Optional[str] = Field(None, max_length=100)

    _name = field_validator("person_name")(_full_name)


class CodeLookup(BaseModel):
    code: str = Field(..., pattern=r"^\d{6}$")
