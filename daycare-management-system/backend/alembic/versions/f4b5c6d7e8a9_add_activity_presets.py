"""add activity_presets table for quick-log buttons (#35)

Revision ID: f4b5c6d7e8a9
Revises: e3a4b5c6d7f8
Create Date: 2026-12-14 15:00:00.000000

Default presets are seeded by GET /activity-presets/ on first use.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'f4b5c6d7e8a9'
down_revision: Union[str, None] = 'e3a4b5c6d7f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'activity_presets',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('label', sa.String(100), nullable=False),
        sa.Column('activity_type', sa.String(50), nullable=False),
        sa.Column('activity_name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('duration_minutes', sa.Integer(), nullable=True),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_activity_presets_is_active', 'activity_presets', ['is_active'])


def downgrade() -> None:
    op.drop_index('ix_activity_presets_is_active', table_name='activity_presets')
    op.drop_table('activity_presets')
