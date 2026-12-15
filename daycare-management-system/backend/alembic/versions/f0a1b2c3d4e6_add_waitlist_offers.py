"""add waitlist_offers and lead check-in columns (enrollment CRM #43, PR 3)

Revision ID: f0a1b2c3d4e6
Revises: b2c3d4e5f6a7
Create Date: 2026-12-15 18:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'f0a1b2c3d4e6'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column('leads', sa.Column('last_checkin_sent_at', sa.DateTime(), nullable=True))
    op.add_column('leads', sa.Column('interest_confirmed_at', sa.DateTime(), nullable=True))
    op.create_table(
        'waitlist_offers',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('lead_id', UUID, sa.ForeignKey('leads.id', ondelete='CASCADE'), nullable=False),
        sa.Column('lead_child_id', UUID, sa.ForeignKey('lead_children.id', ondelete='CASCADE'), nullable=False),
        sa.Column('age_group_id', UUID, sa.ForeignKey('age_groups.id'), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        sa.Column('responded_at', sa.DateTime(), nullable=True),
        sa.Column('response_note', sa.String(255), nullable=True),
        sa.Column('expiring_reminder_sent_at', sa.DateTime(), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('made_by', UUID, sa.ForeignKey('users.id'), nullable=True),
    )
    op.create_index('ix_waitlist_offers_lead_id', 'waitlist_offers', ['lead_id'])
    op.create_index('ix_waitlist_offers_lead_child_id', 'waitlist_offers', ['lead_child_id'])
    op.create_index('ix_waitlist_offers_age_group_id', 'waitlist_offers', ['age_group_id'])
    op.create_index('ix_waitlist_offers_status', 'waitlist_offers', ['status'])


def downgrade() -> None:
    op.drop_index('ix_waitlist_offers_status', table_name='waitlist_offers')
    op.drop_index('ix_waitlist_offers_age_group_id', table_name='waitlist_offers')
    op.drop_index('ix_waitlist_offers_lead_child_id', table_name='waitlist_offers')
    op.drop_index('ix_waitlist_offers_lead_id', table_name='waitlist_offers')
    op.drop_table('waitlist_offers')
    op.drop_column('leads', 'interest_confirmed_at')
    op.drop_column('leads', 'last_checkin_sent_at')
