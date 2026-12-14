# Full Data Export Endpoint
# ============================================

import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.user import User
from app.services.data_export import build_export_zip

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/full")
async def download_full_export(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Download every record as a ZIP of CSV files (one per table).
    Admin only. Credentials (password hashes, tokens, codes) are excluded.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can export all data")

    logger.info("Full data export requested by user %s", current_user.id)
    content = build_export_zip(db)
    filename = f"netcare-export-{date.today().isoformat()}.zip"
    return Response(
        content=content,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
    )
