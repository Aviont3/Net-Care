"""add age_groups, email_templates and email_logs (enrollment CRM #43, PR 1)

Revision ID: a5c6d7e8f9b0
Revises: f4b5c6d7e8a9
Create Date: 2026-12-14 19:00:00.000000

Default email templates are seeded by the API on first use.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'a5c6d7e8f9b0'
down_revision: Union[str, None] = 'f4b5c6d7e8a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _base_columns():
    return [
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        'age_groups',
        *_base_columns(),
        sa.Column('name', sa.String(100), nullable=False, unique=True),
        sa.Column('min_age_months', sa.Integer(), nullable=False),
        sa.Column('max_age_months', sa.Integer(), nullable=False),
        sa.Column('licensed_capacity', sa.Integer(), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint('max_age_months > min_age_months', name='ck_age_groups_range'),
        sa.CheckConstraint('licensed_capacity >= 0', name='ck_age_groups_capacity'),
    )
    op.create_index('ix_age_groups_is_active', 'age_groups', ['is_active'])

    op.create_table(
        'email_templates',
        *_base_columns(),
        sa.Column('key', sa.String(64), nullable=False, unique=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('subject', sa.String(255), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index('ix_email_templates_key', 'email_templates', ['key'])

    op.create_table(
        'email_logs',
        *_base_columns(),
        sa.Column('to_email', sa.String(255), nullable=False),
        sa.Column('template_key', sa.String(64), nullable=True),
        sa.Column('subject', sa.String(255), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('backend', sa.String(20), nullable=False),
        sa.Column('provider_message_id', sa.String(255), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
    )
    op.create_index('ix_email_logs_to_email', 'email_logs', ['to_email'])
    op.create_index('ix_email_logs_template_key', 'email_logs', ['template_key'])


def downgrade() -> None:
    op.drop_index('ix_email_logs_template_key', table_name='email_logs')
    op.drop_index('ix_email_logs_to_email', table_name='email_logs')
    op.drop_table('email_logs')
    op.drop_index('ix_email_templates_key', table_name='email_templates')
    op.drop_table('email_templates')
    op.drop_index('ix_age_groups_is_active', table_name='age_groups')
    op.drop_table('age_groups')
