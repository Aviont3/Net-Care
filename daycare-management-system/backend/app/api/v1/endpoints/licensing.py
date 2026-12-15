# Licensing-Visit-Ready Report (#83)
# ============================================

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.user import User
from app.services.licensing_report import licensing_report

router = APIRouter()


@router.get("/visit-report")
async def get_licensing_visit_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Read-only "ready for your licensing visit" report: children's files,
    staff credentials, sign-in/out, incidents, medications and open alerts,
    each with pass / attention items.
    """
    return licensing_report(db)
