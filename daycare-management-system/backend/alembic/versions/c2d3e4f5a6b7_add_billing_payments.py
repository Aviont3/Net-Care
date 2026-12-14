"""add payments recorded against invoices (#40)

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-12-14 17:30:00.000000

Payments the daycare received by hand (cash, check, money order).
No card or bank details are stored.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'c2d3e4f5a6b7'
down_revision: Union[str, None] = 'b1c2d3e4f5a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'payments',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('invoice_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('invoices.id'), nullable=False),
        sa.Column('parent_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('parents.id'), nullable=False),
        sa.Column('receipt_number', sa.String(32), nullable=False),
        sa.Column('amount', sa.Numeric(10, 2), nullable=False),
        sa.Column('method', sa.String(20), nullable=False),
        sa.Column('paid_on', sa.Date(), nullable=False),
        sa.Column('reference', sa.String(64), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('is_void', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('void_reason', sa.String(500), nullable=True),
        sa.Column('recorded_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('receipt_number', name='uq_payments_receipt_number'),
    )
    op.create_index('ix_payments_invoice_id', 'payments', ['invoice_id'])
    op.create_index('ix_payments_parent_id', 'payments', ['parent_id'])
    op.create_index('ix_payments_paid_on', 'payments', ['paid_on'])
    op.create_index('ix_payments_is_void', 'payments', ['is_void'])


def downgrade() -> None:
    op.drop_index('ix_payments_is_void', table_name='payments')
    op.drop_index('ix_payments_paid_on', table_name='payments')
    op.drop_index('ix_payments_parent_id', table_name='payments')
    op.drop_index('ix_payments_invoice_id', table_name='payments')
    op.drop_table('payments')
