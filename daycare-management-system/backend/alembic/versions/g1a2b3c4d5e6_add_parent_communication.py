"""add parent communication: school info, absences, center events, alerts, messaging (#39)

Revision ID: g1a2b3c4d5e6
Revises: f0a1b2c3d4e6
Create Date: 2026-12-16 06:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'g1a2b3c4d5e6'
down_revision: Union[str, None] = 'f0a1b2c3d4e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)

SCHOOL_COLUMNS = (
    ('school_name', sa.String(255)),
    ('school_grade', sa.String(50)),
    ('school_teacher', sa.String(255)),
    ('school_phone', sa.String(20)),
    ('school_address', sa.String(255)),
    ('school_start_time', sa.Time()),
    ('school_dismissal_time', sa.Time()),
    ('school_transport', sa.String(50)),
    ('school_notes', sa.Text()),
)


def _base():
    return [
        sa.Column('id', UUID, primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    ]


def upgrade() -> None:
    for name, type_ in SCHOOL_COLUMNS:
        op.add_column('children', sa.Column(name, type_, nullable=True))

    op.create_table(
        'center_events',
        *_base(),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('description', sa.Text()),
        sa.Column('event_type', sa.String(20), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.Column('start_time', sa.Time()),
        sa.Column('end_time', sa.Time()),
        sa.Column('location', sa.String(255)),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_by', UUID, sa.ForeignKey('users.id'), nullable=False),
    )
    for col in ('event_type', 'start_date', 'end_date', 'is_active'):
        op.create_index(f'ix_center_events_{col}', 'center_events', [col])

    op.add_column('announcements', sa.Column('category', sa.String(20), nullable=False, server_default='general'))
    op.add_column('announcements', sa.Column('expires_on', sa.Date(), nullable=True))
    op.add_column('announcements', sa.Column('event_id', UUID, sa.ForeignKey('center_events.id', ondelete='SET NULL'), nullable=True))
    op.add_column('announcements', sa.Column('emailed_at', sa.DateTime(), nullable=True))
    op.add_column('announcements', sa.Column('email_count', sa.Integer(), nullable=False, server_default='0'))
    op.create_index('ix_announcements_event_id', 'announcements', ['event_id'])

    op.create_table(
        'announcement_reads',
        *_base(),
        sa.Column('announcement_id', UUID, sa.ForeignKey('announcements.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', UUID, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('read_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('announcement_id', 'user_id', name='uq_announcement_reads_user'),
    )
    op.create_index('ix_announcement_reads_announcement_id', 'announcement_reads', ['announcement_id'])
    op.create_index('ix_announcement_reads_user_id', 'announcement_reads', ['user_id'])

    op.create_table(
        'child_absences',
        *_base(),
        sa.Column('child_id', UUID, sa.ForeignKey('children.id', ondelete='CASCADE'), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.Column('reason', sa.String(20), nullable=False),
        sa.Column('note', sa.Text()),
        sa.Column('reported_by', UUID, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('reported_by_role', sa.String(20), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='active'),
        sa.Column('cancelled_at', sa.DateTime()),
        sa.Column('cancelled_by', UUID, sa.ForeignKey('users.id')),
    )
    for col in ('child_id', 'start_date', 'end_date', 'status'):
        op.create_index(f'ix_child_absences_{col}', 'child_absences', [col])

    op.create_table(
        'message_threads',
        *_base(),
        sa.Column('parent_id', UUID, sa.ForeignKey('parents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('child_id', UUID, sa.ForeignKey('children.id', ondelete='SET NULL'), nullable=True),
        sa.Column('subject', sa.String(255), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        sa.Column('last_message_at', sa.DateTime(), nullable=False),
        sa.Column('staff_unread', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('parent_unread', sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    for col in ('parent_id', 'child_id', 'status', 'last_message_at', 'staff_unread'):
        op.create_index(f'ix_message_threads_{col}', 'message_threads', [col])

    op.create_table(
        'messages',
        *_base(),
        sa.Column('thread_id', UUID, sa.ForeignKey('message_threads.id', ondelete='CASCADE'), nullable=False),
        sa.Column('sender_id', UUID, sa.ForeignKey('users.id'), nullable=False),
        sa.Column('sender_role', sa.String(20), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('read_at', sa.DateTime()),
    )
    op.create_index('ix_messages_thread_id', 'messages', ['thread_id'])


def downgrade() -> None:
    op.drop_index('ix_messages_thread_id', table_name='messages')
    op.drop_table('messages')
    for col in ('parent_id', 'child_id', 'status', 'last_message_at', 'staff_unread'):
        op.drop_index(f'ix_message_threads_{col}', table_name='message_threads')
    op.drop_table('message_threads')
    for col in ('child_id', 'start_date', 'end_date', 'status'):
        op.drop_index(f'ix_child_absences_{col}', table_name='child_absences')
    op.drop_table('child_absences')
    op.drop_index('ix_announcement_reads_user_id', table_name='announcement_reads')
    op.drop_index('ix_announcement_reads_announcement_id', table_name='announcement_reads')
    op.drop_table('announcement_reads')
    op.drop_index('ix_announcements_event_id', table_name='announcements')
    for col in ('email_count', 'emailed_at', 'event_id', 'expires_on', 'category'):
        op.drop_column('announcements', col)
    for col in ('event_type', 'start_date', 'end_date', 'is_active'):
        op.drop_index(f'ix_center_events_{col}', table_name='center_events')
    op.drop_table('center_events')
    for name, _ in reversed(SCHOOL_COLUMNS):
        op.drop_column('children', name)
