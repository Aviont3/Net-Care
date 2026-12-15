"""record-access audit trail (#31): access_log

Revision ID: e5f6a7b8c9d1
Revises: d1e2f3a4b5c7
Create Date: 2026-12-15 09:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'e5f6a7b8c9d1'
down_revision: Union[str, None] = 'd1e2f3a4b5c7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'access_log',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('role', sa.String(length=20), nullable=True),
        sa.Column('method', sa.String(length=10), nullable=False),
        sa.Column('path', sa.String(length=500), nullable=False),
        sa.Column('status_code', sa.Integer(), nullable=False),
        sa.Column('child_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('is_sensitive', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('ip_address', sa.String(length=64), nullable=True),
        sa.Column('user_agent', sa.String(length=255), nullable=True),
    )
    op.create_index('ix_access_log_user_id', 'access_log', ['user_id'])
    op.create_index('ix_access_log_child_id', 'access_log', ['child_id'])
    op.create_index('ix_access_log_is_sensitive', 'access_log', ['is_sensitive'])
    op.create_index('ix_access_log_user_created', 'access_log', ['user_id', 'created_at'])


def downgrade() -> None:
    op.drop_index('ix_access_log_user_created', table_name='access_log')
    op.drop_index('ix_access_log_is_sensitive', table_name='access_log')
    op.drop_index('ix_access_log_child_id', table_name='access_log')
    op.drop_index('ix_access_log_user_id', table_name='access_log')
    op.drop_table('access_log')
