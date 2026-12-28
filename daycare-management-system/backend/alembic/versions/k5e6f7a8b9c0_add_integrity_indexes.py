"""add uniqueness and lookup indexes for attendance, billing and audit

Revision ID: k5e6f7a8b9c0
Revises: j4d5e6f7a8b9
Create Date: 2026-12-28 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "k5e6f7a8b9c0"
down_revision: Union[str, None] = "j4d5e6f7a8b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Keep the earliest row when production already has duplicates.
    op.execute(
        """
        DELETE FROM attendance a
        USING attendance b
        WHERE a.child_id = b.child_id
          AND a.attendance_date = b.attendance_date
          AND (a.created_at > b.created_at OR (a.created_at = b.created_at AND a.id::text > b.id::text))
        """
    )
    op.execute(
        """
        DELETE FROM report_photos
        WHERE report_id IN (
            SELECT a.id
            FROM daily_reports a
            JOIN daily_reports b
              ON a.child_id = b.child_id
             AND a.report_date = b.report_date
            WHERE a.created_at > b.created_at
               OR (a.created_at = b.created_at AND a.id::text > b.id::text)
        )
        """
    )
    op.execute(
        """
        DELETE FROM daily_reports a
        USING daily_reports b
        WHERE a.child_id = b.child_id
          AND a.report_date = b.report_date
          AND (a.created_at > b.created_at OR (a.created_at = b.created_at AND a.id::text > b.id::text))
        """
    )
    op.execute(
        """
        DELETE FROM child_parents a
        USING child_parents b
        WHERE a.child_id = b.child_id
          AND a.parent_id = b.parent_id
          AND (a.created_at > b.created_at OR (a.created_at = b.created_at AND a.id::text > b.id::text))
        """
    )
    op.execute(
        """
        UPDATE invoices
        SET status = 'void'
        WHERE status <> 'void'
          AND id NOT IN (
            SELECT DISTINCT ON (parent_id, period_start, period_end) id
            FROM invoices
            WHERE status <> 'void'
            ORDER BY parent_id, period_start, period_end, created_at, id
          )
        """
    )

    op.create_unique_constraint("uq_attendance_child_date", "attendance", ["child_id", "attendance_date"])
    op.create_unique_constraint("uq_daily_reports_child_date", "daily_reports", ["child_id", "report_date"])
    op.create_unique_constraint("uq_child_parents_child_parent", "child_parents", ["child_id", "parent_id"])
    op.create_index(
        "uq_invoices_parent_period_active",
        "invoices",
        ["parent_id", "period_start", "period_end"],
        unique=True,
        postgresql_where=sa.text("status <> 'void'"),
    )
    op.create_index("ix_children_is_active", "children", ["is_active"])
    op.create_index("ix_access_log_created_at", "access_log", ["created_at"])
    op.create_index("ix_invoices_due_date", "invoices", ["due_date"])
    op.create_index("ix_payments_paid_on", "payments", ["paid_on"])


def downgrade() -> None:
    op.drop_index("ix_payments_paid_on", table_name="payments")
    op.drop_index("ix_invoices_due_date", table_name="invoices")
    op.drop_index("ix_access_log_created_at", table_name="access_log")
    op.drop_index("ix_children_is_active", table_name="children")
    op.drop_index("uq_invoices_parent_period_active", table_name="invoices")
    op.drop_constraint("uq_child_parents_child_parent", "child_parents", type_="unique")
    op.drop_constraint("uq_daily_reports_child_date", "daily_reports", type_="unique")
    op.drop_constraint("uq_attendance_child_date", "attendance", type_="unique")
