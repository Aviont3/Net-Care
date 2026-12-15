"""add leads, lead_children and lead_events (enrollment CRM #43, PR 2)

Revision ID: d0e1f2a3b4c5
Revises: e5f6a7b8c9d1
Create Date: 2026-12-15 06:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'd0e1f2a3b4c5'
down_revision: Union[str, None] = 'e5f6a7b8c9d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)


def _base_columns():
    return [
        sa.Column('id', UUID, primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        'leads',
        *_base_columns(),
        sa.Column('parent_first_name', sa.String(100), nullable=False),
        sa.Column('parent_last_name', sa.String(100), nullable=False),
        sa.Column('email', sa.String(255), nullable=True),
        sa.Column('phone', sa.String(20), nullable=True),
        sa.Column('preferred_contact', sa.String(20), nullable=True),
        sa.Column('source', sa.String(50), nullable=False, server_default='website'),
        sa.Column('heard_about', sa.String(255), nullable=True),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('stage', sa.String(20), nullable=False, server_default='inquiry'),
        sa.Column('stage_changed_at', sa.DateTime(), nullable=False),
        sa.Column('priority_tier', sa.String(20), nullable=False, server_default='standard'),
        sa.Column('waitlist_added_at', sa.DateTime(), nullable=True),
        sa.Column('lost_reason', sa.String(255), nullable=True),
        sa.Column('tour_at', sa.DateTime(), nullable=True),
        sa.Column('tour_outcome', sa.String(20), nullable=True),
        sa.Column('tour_reminder_sent_at', sa.DateTime(), nullable=True),
        sa.Column('status_token', sa.String(64), nullable=False, unique=True),
        sa.Column('assigned_to', UUID, sa.ForeignKey('users.id'), nullable=True),
    )
    op.create_index('ix_leads_email', 'leads', ['email'])
    op.create_index('ix_leads_stage', 'leads', ['stage'])
    op.create_index('ix_leads_status_token', 'leads', ['status_token'])

    op.create_table(
        'lead_children',
        *_base_columns(),
        sa.Column('lead_id', UUID, sa.ForeignKey('leads.id', ondelete='CASCADE'), nullable=False),
        sa.Column('first_name', sa.String(100), nullable=False),
        sa.Column('last_name', sa.String(100), nullable=True),
        sa.Column('birth_date', sa.Date(), nullable=True),
        sa.Column('due_date', sa.Date(), nullable=True),
        sa.Column('desired_start_date', sa.Date(), nullable=True),
        sa.Column('days_needed', sa.String(50), nullable=True),
        sa.Column('age_group_id', UUID, sa.ForeignKey('age_groups.id'), nullable=True),
        sa.Column('converted_child_id', UUID, sa.ForeignKey('children.id'), nullable=True),
    )
    op.create_index('ix_lead_children_lead_id', 'lead_children', ['lead_id'])
    op.create_index('ix_lead_children_age_group_id', 'lead_children', ['age_group_id'])

    op.create_table(
        'lead_events',
        *_base_columns(),
        sa.Column('lead_id', UUID, sa.ForeignKey('leads.id', ondelete='CASCADE'), nullable=False),
        sa.Column('type', sa.String(30), nullable=False),
        sa.Column('actor_id', UUID, sa.ForeignKey('users.id'), nullable=True),
        sa.Column('detail', sa.Text(), nullable=True),
    )
    op.create_index('ix_lead_events_lead_id', 'lead_events', ['lead_id'])


def downgrade() -> None:
    op.drop_index('ix_lead_events_lead_id', table_name='lead_events')
    op.drop_table('lead_events')
    op.drop_index('ix_lead_children_age_group_id', table_name='lead_children')
    op.drop_index('ix_lead_children_lead_id', table_name='lead_children')
    op.drop_table('lead_children')
    op.drop_index('ix_leads_status_token', table_name='leads')
    op.drop_index('ix_leads_stage', table_name='leads')
    op.drop_index('ix_leads_email', table_name='leads')
    op.drop_table('leads')
