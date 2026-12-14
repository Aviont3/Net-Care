# Age Group Endpoints (enrollment CRM, issue #43)
# ============================================
# Licensed age groups and capacity. Staff can read; admins manage.
# Open spots = licensed capacity minus active children whose age today falls
# in the group. Accepted waitlist offers will also count once offers ship.

from datetime import date
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.child import Child
from app.models.enrollment_crm import AgeGroup
from app.models.user import User
from app.schemas.enrollment_crm import (
    AgeGroupCapacity,
    AgeGroupCreate,
    AgeGroupResponse,
    AgeGroupUpdate,
)

router = APIRouter()


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can manage age groups")


def age_in_months(dob: date, on: date) -> int:
    months = (on.year - dob.year) * 12 + (on.month - dob.month)
    if on.day < dob.day:
        months -= 1
    return months


def _check_overlap(db: Session, min_m: int, max_m: int, exclude_id: UUID = None) -> None:
    query = db.query(AgeGroup).filter(
        AgeGroup.is_active == True,  # noqa: E712
        AgeGroup.min_age_months < max_m,
        AgeGroup.max_age_months > min_m,
    )
    if exclude_id is not None:
        query = query.filter(AgeGroup.id != exclude_id)
    clash = query.first()
    if clash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ages overlap with '{clash.name}' ({clash.min_age_months}-{clash.max_age_months} months)",
        )


def _get_or_404(db: Session, group_id: UUID) -> AgeGroup:
    group = db.query(AgeGroup).filter(AgeGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Age group not found")
    return group


@router.get("/", response_model=List[AgeGroupResponse])
async def list_age_groups(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(AgeGroup)
    if not include_inactive:
        query = query.filter(AgeGroup.is_active == True)  # noqa: E712
    return query.order_by(AgeGroup.sort_order, AgeGroup.min_age_months).all()


@router.get("/capacity", response_model=List[AgeGroupCapacity])
async def capacity(
    on: date = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Enrolled children and open spots per active age group (by age today, or on `on`)."""
    on = on or date.today()
    groups = (
        db.query(AgeGroup)
        .filter(AgeGroup.is_active == True)  # noqa: E712
        .order_by(AgeGroup.sort_order, AgeGroup.min_age_months)
        .all()
    )
    dobs = [
        dob for (dob,) in db.query(Child.date_of_birth).filter(
            Child.is_active == True,  # noqa: E712
            Child.enrollment_date <= on,
        ).all()
    ]
    ages = [age_in_months(d, on) for d in dobs]
    result = []
    for g in groups:
        enrolled = sum(1 for a in ages if g.min_age_months <= a < g.max_age_months)
        item = AgeGroupCapacity.model_validate(
            {**AgeGroupResponse.model_validate(g).model_dump(), "enrolled_count": enrolled,
             "open_spots": max(g.licensed_capacity - enrolled, 0)}
        )
        result.append(item)
    return result


@router.post("/", response_model=AgeGroupResponse, status_code=status.HTTP_201_CREATED)
async def create_age_group(
    data: AgeGroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    if db.query(AgeGroup).filter(AgeGroup.name == data.name).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An age group with this name exists")
    _check_overlap(db, data.min_age_months, data.max_age_months)
    group = AgeGroup(**data.model_dump())
    db.add(group)
    db.commit()
    db.refresh(group)
    return group


@router.put("/{group_id}", response_model=AgeGroupResponse)
async def update_age_group(
    group_id: UUID,
    data: AgeGroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    group = _get_or_404(db, group_id)
    changes = data.model_dump(exclude_unset=True)
    min_m = changes.get("min_age_months", group.min_age_months)
    max_m = changes.get("max_age_months", group.max_age_months)
    if max_m <= min_m:
        raise HTTPException(status_code=422, detail="max_age_months must be greater than min_age_months")
    if "name" in changes and changes["name"] != group.name:
        if db.query(AgeGroup).filter(AgeGroup.name == changes["name"]).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An age group with this name exists")
    if changes.get("is_active", group.is_active):
        _check_overlap(db, min_m, max_m, exclude_id=group.id)
    for field, value in changes.items():
        setattr(group, field, value)
    db.commit()
    db.refresh(group)
    return group


@router.delete("/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_age_group(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Hide an age group. It is kept so waitlist history still points to it."""
    _require_admin(current_user)
    group = _get_or_404(db, group_id)
    group.is_active = False
    db.commit()
