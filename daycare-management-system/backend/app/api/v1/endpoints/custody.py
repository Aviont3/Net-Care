# Custody & Guardian Access Endpoints (#26)
# ============================================

import json
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.audit import AuditLog
from app.models.child import Child, ChildParent, Parent
from app.models.user import User
from app.services.custody import ACCESS_LEVELS, change_custody, pickup_alert, pickup_allowed, portal_allowed

router = APIRouter()


class CustodyUpdate(BaseModel):
    access_level: Optional[str] = None
    can_pickup: Optional[bool] = None
    has_custody: Optional[bool] = None
    custody_notes: Optional[str] = None
    court_order_reference: Optional[str] = Field(None, max_length=255)
    reason: str = Field(..., min_length=5, description="Why the change was made (kept in the audit trail)")


def _require_director(user: User):
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the director can view or change custody details")


def _link_out(link: ChildParent, parent: Parent, director: bool) -> dict:
    out = {
        "child_parent_id": str(link.id),
        "parent_id": str(parent.id),
        "guardian_name": f"{parent.first_name} {parent.last_name}",
        "relationship_type": link.relationship_type,
        "access_level": link.access_level or "full",
        "has_custody": link.has_custody,
        "can_pickup": link.can_pickup,
        "portal_access": portal_allowed(link),
        "pickup_allowed": pickup_allowed(link),
        "alert": pickup_alert(link),
    }
    if director:
        out["custody_notes"] = link.custody_notes
        out["court_order_reference"] = link.court_order_reference
    return out


@router.get("/children/{child_id}")
async def get_child_custody(
    child_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Guardians of a child with their access and pickup status. Notes and court-order details are director-only."""
    child = db.query(Child).filter(Child.id == child_id).first()
    if not child:
        raise HTTPException(status_code=404, detail="Child not found")
    rows = (
        db.query(ChildParent, Parent)
        .join(Parent, Parent.id == ChildParent.parent_id)
        .filter(ChildParent.child_id == child_id)
        .order_by(ChildParent.is_primary.desc(), Parent.last_name)
        .all()
    )
    director = current_user.role == "admin"
    return {"child_id": str(child_id), "guardians": [_link_out(l, p, director) for l, p in rows]}


@router.patch("/links/{child_parent_id}")
async def update_custody(
    child_parent_id: UUID,
    data: CustodyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Director-only: change a guardian's access level, custody or pickup flags,
    notes or court-order reference. A reason is required and recorded in the
    audit trail. Changing access or pickup signs the guardian out everywhere.
    """
    _require_director(current_user)
    link = db.query(ChildParent).filter(ChildParent.id == child_parent_id).first()
    if not link:
        raise HTTPException(status_code=404, detail="Guardian link not found")
    changes = data.model_dump(exclude_unset=True, exclude={"reason"})
    if "access_level" in changes and changes["access_level"] not in ACCESS_LEVELS:
        raise HTTPException(status_code=422, detail=f"access_level must be one of: {', '.join(ACCESS_LEVELS)}")
    entry = change_custody(db, link, changes, current_user, data.reason.strip())
    parent = db.query(Parent).filter(Parent.id == link.parent_id).first()
    return {"changed": entry is not None, "guardian": _link_out(link, parent, True)}


@router.get("/children/{child_id}/history")
async def get_custody_history(
    child_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Director-only: every custody change for a child, newest first."""
    _require_director(current_user)
    rows = (
        db.query(AuditLog, User.first_name, User.last_name)
        .join(User, User.id == AuditLog.actor_id)
        .filter(AuditLog.child_id == child_id, AuditLog.action == "custody_change")
        .order_by(AuditLog.created_at.desc())
        .all()
    )
    return [
        {
            "id": str(a.id),
            "changed_at": a.created_at.isoformat(),
            "changed_by": f"{f} {l}",
            "child_parent_id": str(a.entity_id),
            "before": json.loads(a.old_value or "{}"),
            "after": json.loads(a.new_value or "{}"),
            "reason": a.reason,
        }
        for a, f, l in rows
    ]
