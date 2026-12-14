"""add subsidies and link invoice line items to them (#40)

Revision ID: e4f5a6b7c8d9
Revises: d3e4f5a6b7c8
Create Date: 2026-12-14 18:30:00.000000

Child care assistance or vouchers that pay part of a child's tuition.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'e4f5a6b7c8d9'
down_revision: Union[str, None] = 'd3e4f5a6b7c8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'subsidies',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('child_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('children.id'), nullable=False),
        sa.Column('program_name', sa.String(100), nullable=False),
        sa.Column('payer', sa.String(150), nullable=True),
        sa.Column('authorization_number', sa.String(64), nullable=True),
        sa.Column('amount', sa.Numeric(10, 2), nullable=False),
        sa.Column('frequency', sa.String(20), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_subsidies_child_id', 'subsidies', ['child_id'])
    op.create_index('ix_subsidies_end_date', 'subsidies', ['end_date'])
    op.create_index('ix_subsidies_is_active', 'subsidies', ['is_active'])

    op.add_column(
        'invoice_line_items',
        sa.Column('subsidy_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('subsidies.id'), nullable=True),
    )
    op.create_index('ix_invoice_line_items_subsidy_id', 'invoice_line_items', ['subsidy_id'])


def downgrade() -> None:
    op.drop_index('ix_invoice_line_items_subsidy_id', table_name='invoice_line_items')
    op.drop_column('invoice_line_items', 'subsidy_id')
    op.drop_index('ix_subsidies_is_active', table_name='subsidies')
    op.drop_index('ix_subsidies_end_date', table_name='subsidies')
    op.drop_index('ix_subsidies_child_id', table_name='subsidies')
    op.drop_table('subsidies')
