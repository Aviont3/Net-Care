"""add provider_subscriptions: the provider's own Net Care plan (#99)

Revision ID: h1a2b3c4d5e6
Revises: g1a2b3c4d5e6
Create Date: 2026-12-16 07:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'h1a2b3c4d5e6'
down_revision: Union[str, None] = 'g1a2b3c4d5e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'provider_subscriptions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('plan', sa.String(20)),
        sa.Column('interval', sa.String(10)),
        sa.Column('status', sa.String(20), nullable=False, server_default='trialing'),
        sa.Column('trial_started_at', sa.DateTime(), nullable=False),
        sa.Column('trial_ends_at', sa.DateTime(), nullable=False),
        sa.Column('stripe_customer_id', sa.String(255)),
        sa.Column('stripe_subscription_id', sa.String(255)),
        sa.Column('stripe_price_id', sa.String(255)),
        sa.Column('current_period_end', sa.DateTime()),
        sa.Column('cancel_at_period_end', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('canceled_at', sa.DateTime()),
        sa.Column('billed_children', sa.Integer()),
        sa.Column('trial_ending_notified_at', sa.DateTime()),
        sa.Column('trial_ended_notified_at', sa.DateTime()),
        sa.Column('payment_failed_invoice_id', sa.String(255)),
    )
    op.create_index('ix_provider_subscriptions_stripe_customer_id', 'provider_subscriptions', ['stripe_customer_id'])
    op.create_index('ix_provider_subscriptions_stripe_subscription_id', 'provider_subscriptions', ['stripe_subscription_id'])


def downgrade() -> None:
    op.drop_index('ix_provider_subscriptions_stripe_subscription_id', table_name='provider_subscriptions')
    op.drop_index('ix_provider_subscriptions_stripe_customer_id', table_name='provider_subscriptions')
    op.drop_table('provider_subscriptions')
