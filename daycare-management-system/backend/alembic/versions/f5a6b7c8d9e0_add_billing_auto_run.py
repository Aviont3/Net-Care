"""add automatic billing run settings (#40)

Revision ID: f5a6b7c8d9e0
Revises: e4f5a6b7c8d9
Create Date: 2026-12-14 19:30:00.000000

Lets a daily job create the month's invoices and add late fees.
Off by default.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'f5a6b7c8d9e0'
down_revision: Union[str, None] = 'e4f5a6b7c8d9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('billing_settings', sa.Column('auto_invoice_enabled', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('billing_settings', sa.Column('invoice_day', sa.Integer(), nullable=False, server_default='1'))
    op.add_column('billing_settings', sa.Column('invoice_due_days', sa.Integer(), nullable=False, server_default='5'))
    op.add_column('billing_settings', sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('billing_settings', sa.Column('last_run_note', sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column('billing_settings', 'last_run_note')
    op.drop_column('billing_settings', 'last_run_at')
    op.drop_column('billing_settings', 'invoice_due_days')
    op.drop_column('billing_settings', 'invoice_day')
    op.drop_column('billing_settings', 'auto_invoice_enabled')
