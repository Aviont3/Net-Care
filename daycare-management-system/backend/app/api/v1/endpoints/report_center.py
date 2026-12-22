# Reports hub: attendance, enrollment, meals, health & safety, billing
# ============================================
# Staff-only at router level (app/api/v1/router.py). Billing is admin-only.

import csv
import io
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.user import User
from app.services.csv_safety import csv_safe
from app.services.reports_hub import REPORTS, ReportError, build_report

router = APIRouter()


def _visible(user: User):
    return [k for k, spec in REPORTS.items() if not spec["admin_only"] or user.role == "admin"]


@router.get("/")
async def list_reports(current_user: User = Depends(get_current_user)):
    """The reports this user can open."""
    return [{"key": k, "title": REPORTS[k]["title"], "admin_only": REPORTS[k]["admin_only"]}
            for k in _visible(current_user)]


@router.get("/{report_key}")
async def get_report(
    report_key: str,
    start: Optional[date] = Query(None, description="First day (default: 30 days before end)"),
    end: Optional[date] = Query(None, description="Last day (default: today)"),
    format: str = Query("json", pattern="^(json|csv)$"),
    table: Optional[str] = Query(None, description="Which table to export as CSV (default: the first)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """One report for a date range, as JSON or one of its tables as CSV."""
    spec = REPORTS.get(report_key)
    if not spec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if spec["admin_only"] and current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only an admin can open this report")

    end = end or date.today()
    start = start or end - timedelta(days=29)
    try:
        report = build_report(db, report_key, start, end)
    except ReportError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if format == "json":
        return report

    tables = {t["key"]: t for t in report["tables"]}
    chosen = tables.get(table) if table else report["tables"][0]
    if not chosen:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"table must be one of: {', '.join(tables)}")
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([c["label"] for c in chosen["columns"]])
    for row in chosen["rows"]:
        writer.writerow([csv_safe(row.get(c["key"], "")) for c in chosen["columns"]])
    filename = f"{report_key}_{chosen['key']}_{start.isoformat()}_{end.isoformat()}.csv"
    return StreamingResponse(
        iter([out.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
