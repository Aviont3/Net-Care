# Payment provider webhooks (#40)
# ============================================
# Public: Stripe calls this, not a signed-in user. Every request must carry
# a valid Stripe-Signature for STRIPE_WEBHOOK_SECRET or it is rejected.

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import provider_plan, stripe_payments

router = APIRouter()


@router.post("/stripe")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    if not stripe_payments.is_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Online payments aren't set up")
    payload = await request.body()
    try:
        event = stripe_payments.construct_event(payload, request.headers.get("stripe-signature"))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid signature")
    result = stripe_payments.handle_event(db, event)
    return {"received": True, **result}


@router.post("/netcare-plan")
async def netcare_plan_webhook(request: Request, db: Session = Depends(get_db)):
    """Net Care's own Stripe account: the provider's plan subscription (#99)."""
    if not provider_plan.is_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Plan billing isn't set up")
    payload = await request.body()
    try:
        event = provider_plan.construct_event(payload, request.headers.get("stripe-signature"))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid signature")
    result = provider_plan.handle_event(db, event)
    return {"received": True, **result}
