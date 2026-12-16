# Net Care plan endpoints (#99)
# ============================================
# The provider's own Net Care subscription: status, choose a plan, change
# it, cancel or undo cancelling, Stripe's billing page, and past bills.
# Admins only; staff get 403 (parents never reach this router).

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.user import User
from app.services import provider_plan
from app.services.provider_plan import PlanError, PlanNotConfigured

router = APIRouter()


class PlanChoice(BaseModel):
    plan: Literal["home", "center", "founding"]
    interval: Literal["month", "year"] = "month"


def _admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only an admin can manage the Net Care plan")
    return current_user


def _configured() -> None:
    if not provider_plan.is_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Plan billing isn't set up")


def _run(fn, *args):
    _configured()
    try:
        return fn(*args)
    except PlanError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except PlanNotConfigured:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Plan billing isn't set up")


@router.get("")
def plan_status(db: Session = Depends(get_db), admin: User = Depends(_admin)):
    return provider_plan.status_payload(db)


@router.post("/checkout")
def plan_checkout(choice: PlanChoice, db: Session = Depends(get_db), admin: User = Depends(_admin)):
    return _run(provider_plan.create_checkout, db, choice.plan, choice.interval, admin)


@router.post("/change")
def plan_change(choice: PlanChoice, db: Session = Depends(get_db), admin: User = Depends(_admin)):
    _run(provider_plan.change_plan, db, choice.plan, choice.interval)
    return provider_plan.status_payload(db)


@router.post("/cancel")
def plan_cancel(db: Session = Depends(get_db), admin: User = Depends(_admin)):
    _run(provider_plan.set_cancel, db, True)
    return provider_plan.status_payload(db)


@router.post("/resume")
def plan_resume(db: Session = Depends(get_db), admin: User = Depends(_admin)):
    _run(provider_plan.set_cancel, db, False)
    return provider_plan.status_payload(db)


@router.post("/portal")
def plan_portal(db: Session = Depends(get_db), admin: User = Depends(_admin)):
    return {"url": _run(provider_plan.portal_url, db)}


@router.get("/invoices")
def plan_invoices(db: Session = Depends(get_db), admin: User = Depends(_admin)):
    return {"invoices": _run(provider_plan.list_invoices, db)}
