"""add billing settings for late fees and sibling discounts (#40)

Revision ID: d3e4f5a6b7c8
Revises: c2d3e4f5a6b7
Create Date: 2026-12-14 18:00:00.000000

One row of billing rules. Late fees and the sibling discount start off.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'd3e4f5a6b7c8'
down_revision: Union[str, None] = 'c2d3e4f5a6b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'billing_settings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('late_fee_enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('late_fee_amount', sa.Numeric(10, 2), nullable=False, server_default='0'),
        sa.Column('late_fee_grace_days', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('sibling_discount_enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('sibling_discount_percent', sa.Numeric(5, 2), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('billing_settings')
