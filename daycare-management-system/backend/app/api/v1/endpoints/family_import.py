# Family CSV Import Endpoints (#81)
# ============================================

import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.user import User
from app.services import family_import

logger = logging.getLogger(__name__)
router = APIRouter()


async def _analyze(file: UploadFile, mapping: Optional[str], db: Session) -> dict:
    overrides = None
    if mapping:
        try:
            overrides = json.loads(mapping)
            if not isinstance(overrides, dict):
                raise ValueError
        except ValueError:
            raise HTTPException(status_code=422, detail="mapping must be a JSON object of {field: header}")
    raw = await file.read(family_import.MAX_BYTES + 1)
    try:
        return family_import.analyze(db, raw, overrides)
    except family_import.ImportFileError as e:
        raise HTTPException(status_code=422, detail=str(e))


def _require_admin(user: User):
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can import families")


def _public(analysis: dict) -> dict:
    out = {k: v for k, v in analysis.items() if k != "results"}
    out["results"] = [r.public() for r in analysis["results"]]
    return out


@router.post("/families/preview")
async def preview_family_import(
    file: UploadFile = File(...),
    mapping: Optional[str] = Form(None, description='Optional JSON {field: header} to override column matching'),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Parse and validate a CSV of children and guardians. Saves nothing."""
    _require_admin(current_user)
    return _public(await _analyze(file, mapping, db))


@router.post("/families/commit", status_code=status.HTTP_201_CREATED)
async def commit_family_import(
    file: UploadFile = File(...),
    mapping: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Import the valid, non-duplicate rows of the CSV in one transaction."""
    _require_admin(current_user)
    analysis = await _analyze(file, mapping, db)
    if analysis["required_missing"]:
        raise HTTPException(status_code=422, detail=f"Map these columns first: {', '.join(analysis['required_missing'])}")
    result = family_import.commit(db, analysis, current_user.id)
    logger.info("Family import by %s: %s", current_user.id, result)
    return {**result, "results": [r.public() for r in analysis["results"]]}
