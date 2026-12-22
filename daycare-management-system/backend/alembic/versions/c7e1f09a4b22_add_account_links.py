"""add password reset links and parent invite expiry

Revision ID: c7e1f09a4b22
Revises: h2b3c4d5e6f7
Create Date: 2026-12-22 19:30:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'c7e1f09a4b22'
down_revision: Union[str, None] = 'h2b3c4d5e6f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('reset_token_hash', sa.String(64), nullable=True))
    op.add_column('users', sa.Column('reset_token_expires_at', sa.DateTime(), nullable=True))
    op.create_index('ix_users_reset_token_hash', 'users', ['reset_token_hash'], unique=True)
    op.add_column('parents', sa.Column('invite_expires_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column('parents', 'invite_expires_at')
    op.drop_index('ix_users_reset_token_hash', table_name='users')
    op.drop_column('users', 'reset_token_expires_at')
    op.drop_column('users', 'reset_token_hash')
