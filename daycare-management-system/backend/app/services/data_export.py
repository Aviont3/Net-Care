"""
Full Data Export
================
Builds a ZIP with one CSV per database table, so a provider can take all of
their records with them at any time (competitive plan: "a full data export
on the way out").

Every table registered on the SQLAlchemy metadata is exported, so tables
added later (billing, waitlist, ...) are included without changes here.

Credentials are never exported: password hashes, tokens, secrets, invite and
check-in codes, and pickup password hints are dropped by column name.
"""
import csv
import io
import json
import re
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.database import Base
from app.services.csv_safety import csv_safe

# Column names that hold credentials. Matched case-insensitively.
_SECRET_COLUMN = re.compile(r"(password|token|secret|api_key|invite_code|checkin_code|pickup_code)", re.IGNORECASE)


def _is_secret(column_name: str) -> bool:
    return bool(_SECRET_COLUMN.search(column_name)) and column_name != "requires_password"


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, default=str)
    return csv_safe(str(value))


def export_tables(db: Session) -> list[dict]:
    """Return [{"table", "columns", "rows"}] for every table, secrets removed."""
    out = []
    for table in Base.metadata.sorted_tables:
        columns = [c for c in table.columns if not _is_secret(c.name)]
        rows = db.execute(table.select().with_only_columns(*columns)).all()
        out.append({"table": table.name, "columns": [c.name for c in columns], "rows": rows})
    return out


def build_export_zip(db: Session) -> bytes:
    tables = export_tables(db)
    buf = io.BytesIO()
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for t in tables:
            text = io.StringIO()
            writer = csv.writer(text)
            writer.writerow(t["columns"])
            for row in t["rows"]:
                writer.writerow([_cell(v) for v in row])
            zf.writestr(f"{t['table']}.csv", text.getvalue())
        readme = [
            "Net Care data export",
            f"Generated: {generated}",
            "",
            "One CSV file per table. Columns holding passwords, tokens, invite codes,",
            "check-in codes and pickup password hints are left out on purpose.",
            "Rows link to each other by id (for example attendance.child_id -> children.id).",
            "",
            "Files:",
        ] + [f"  {t['table']}.csv  ({len(t['rows'])} rows)" for t in tables]
        zf.writestr("README.txt", "\n".join(readme) + "\n")
    return buf.getvalue()
