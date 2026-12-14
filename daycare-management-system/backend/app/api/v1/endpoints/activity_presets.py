# Activity Preset Endpoints (quick-log buttons, issue #35)
# ============================================

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.daily_operations import ActivityPreset
from app.models.user import User
from app.schemas.activity_preset import (
    ActivityPresetCreate,
    ActivityPresetResponse,
    ActivityPresetUpdate,
)

router = APIRouter()

# Seeded the first time a center loads its presets. Admins can edit or hide
# any of them; hidden presets are kept so the defaults never come back.
DEFAULT_PRESETS = [
    {"label": "Diaper (wet)",   "activity_type": "diaper",  "activity_name": "Diaper change", "description": "Wet"},
    {"label": "Diaper (BM)",    "activity_type": "diaper",  "activity_name": "Diaper change", "description": "BM"},
    {"label": "Diaper (dry)",   "activity_type": "diaper",  "activity_name": "Diaper check",  "description": "Dry"},
    {"label": "Bottle 4 oz",    "activity_type": "meal",    "activity_name": "Bottle",        "description": "4 oz"},
    {"label": "Bottle 6 oz",    "activity_type": "meal",    "activity_name": "Bottle",        "description": "6 oz"},
    {"label": "Bottle 8 oz",    "activity_type": "meal",    "activity_name": "Bottle",        "description": "8 oz"},
    {"label": "Nap start",      "activity_type": "nap",     "activity_name": "Nap started"},
    {"label": "Nap end",        "activity_type": "nap",     "activity_name": "Nap ended"},
    {"label": "Snack",          "activity_type": "meal",    "activity_name": "Snack"},
    {"label": "Outdoor play",   "activity_type": "outdoor", "activity_name": "Outdoor play"},
    {"label": "Circle time",    "activity_type": "learning", "activity_name": "Circle time"},
]


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can manage presets")


def _get_or_404(db: Session, preset_id: UUID) -> ActivityPreset:
    preset = db.query(ActivityPreset).filter(ActivityPreset.id == preset_id).first()
    if not preset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
    return preset


@router.get("/", response_model=List[ActivityPresetResponse])
async def list_presets(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List quick-log presets in display order. Seeds the defaults on first use."""
    if current_user.role not in ("admin", "staff"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")

    if db.query(ActivityPreset).count() == 0:
        for i, data in enumerate(DEFAULT_PRESETS):
            db.add(ActivityPreset(**data, sort_order=i))
        db.commit()

    query = db.query(ActivityPreset)
    if not include_inactive:
        query = query.filter(ActivityPreset.is_active == True)  # noqa: E712
    return query.order_by(ActivityPreset.sort_order, ActivityPreset.label).all()


@router.post("/", response_model=ActivityPresetResponse, status_code=status.HTTP_201_CREATED)
async def create_preset(
    data: ActivityPresetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Add a center-wide quick-log preset (admin only)."""
    _require_admin(current_user)
    preset = ActivityPreset(**data.model_dump())
    db.add(preset)
    db.commit()
    db.refresh(preset)
    return preset


@router.put("/{preset_id}", response_model=ActivityPresetResponse)
async def update_preset(
    preset_id: UUID,
    data: ActivityPresetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Edit, reorder, hide or restore a preset (admin only)."""
    _require_admin(current_user)
    preset = _get_or_404(db, preset_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(preset, field, value)
    db.commit()
    db.refresh(preset)
    return preset


@router.delete("/{preset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def hide_preset(
    preset_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Hide a preset (admin only). It stays restorable via PUT is_active=true."""
    _require_admin(current_user)
    preset = _get_or_404(db, preset_id)
    preset.is_active = False
    db.commit()
