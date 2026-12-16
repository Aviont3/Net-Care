"""add push notifications: subscriptions, preferences, outbox (#38)

Revision ID: h2b3c4d5e6f7
Revises: g1a2b3c4d5e6
Create Date: 2026-12-16 07:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'h2b3c4d5e6f7'
down_revision: Union[str, None] = 'g1a2b3c4d5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)
PREF_COLUMNS = ('checkin', 'incidents', 'messages', 'alerts', 'daily_updates', 'absences')


def _base():
    return [
        sa.Column('id', UUID, primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        'push_subscriptions',
        *_base(),
        sa.Column('user_id', UUID, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('endpoint', sa.String(2048), nullable=False, unique=True),
        sa.Column('p256dh', sa.String(255), nullable=False),
        sa.Column('auth', sa.String(255), nullable=False),
        sa.Column('user_agent', sa.String(255)),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('failure_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('last_success_at', sa.DateTime()),
    )
    op.create_index('ix_push_subscriptions_user_id', 'push_subscriptions', ['user_id'])

    op.create_table(
        'notification_preferences',
        *_base(),
        sa.Column('user_id', UUID, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True),
        *[sa.Column(c, sa.Boolean(), nullable=False, server_default=sa.true()) for c in PREF_COLUMNS],
    )

    op.create_table(
        'push_notifications',
        *_base(),
        sa.Column('user_id', UUID, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('category', sa.String(30), nullable=False),
        sa.Column('title', sa.String(120), nullable=False),
        sa.Column('body', sa.String(255), nullable=False, server_default=''),
        sa.Column('url', sa.String(255), nullable=False, server_default='/'),
        sa.Column('tag', sa.String(100)),
        sa.Column('child_id', UUID, sa.ForeignKey('children.id', ondelete='CASCADE'), nullable=True),
        sa.Column('source_type', sa.String(30)),
        sa.Column('source_id', UUID),
        sa.Column('send_after', sa.DateTime(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='pending'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('sent_at', sa.DateTime()),
    )
    op.create_index('ix_push_notifications_user_id', 'push_notifications', ['user_id'])
    op.create_index('ix_push_notifications_status_send_after', 'push_notifications', ['status', 'send_after'])


def downgrade() -> None:
    op.drop_index('ix_push_notifications_status_send_after', table_name='push_notifications')
    op.drop_index('ix_push_notifications_user_id', table_name='push_notifications')
    op.drop_table('push_notifications')
    op.drop_table('notification_preferences')
    op.drop_index('ix_push_subscriptions_user_id', table_name='push_subscriptions')
    op.drop_table('push_subscriptions')
