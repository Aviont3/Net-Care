"""add billing settings, subsidies and payments (#40)

Revision ID: b2c3d4e5f6a7
Revises: b1c2d3e4f5a6
Create Date: 2026-12-15 06:00:00.000000

Late fees, sibling discounts, subsidy/voucher credits, and payments
recorded by hand or received through Stripe.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'b1c2d3e4f5a6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('invoices', sa.Column('sent_at', sa.DateTime(), nullable=True))

    op.create_table(
        'billing_settings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('invoice_due_days', sa.Integer(), nullable=False, server_default='7'),
        sa.Column('late_fee_enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('late_fee_type', sa.String(10), nullable=False, server_default='flat'),
        sa.Column('late_fee_amount', sa.Numeric(10, 2), nullable=False, server_default='0'),
        sa.Column('late_fee_grace_days', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('sibling_discount_enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('sibling_discount_type', sa.String(10), nullable=False, server_default='percent'),
        sa.Column('sibling_discount_amount', sa.Numeric(10, 2), nullable=False, server_default='0'),
        sa.Column('auto_generate_enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('auto_generate_day', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('auto_send_invoices', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('last_scheduled_run', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )

    op.create_table(
        'child_subsidies',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('child_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('children.id'), nullable=False),
        sa.Column('agency_name', sa.String(150), nullable=False),
        sa.Column('case_number', sa.String(100), nullable=True),
        sa.Column('amount_type', sa.String(10), nullable=False, server_default='fixed'),
        sa.Column('amount', sa.Numeric(10, 2), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_child_subsidies_child_id', 'child_subsidies', ['child_id'])
    op.create_index('ix_child_subsidies_is_active', 'child_subsidies', ['is_active'])

    op.create_table(
        'payments',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('invoice_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('invoices.id'), nullable=False),
        sa.Column('parent_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('parents.id'), nullable=False),
        sa.Column('amount', sa.Numeric(10, 2), nullable=False),
        sa.Column('method', sa.String(20), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='succeeded'),
        sa.Column('source', sa.String(20), nullable=False, server_default='manual'),
        sa.Column('paid_on', sa.Date(), nullable=False),
        sa.Column('reference', sa.String(100), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('stripe_checkout_session_id', sa.String(255), nullable=True),
        sa.Column('stripe_payment_intent_id', sa.String(255), nullable=True),
        sa.Column('recorded_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('stripe_checkout_session_id', name='uq_payments_stripe_checkout_session_id'),
    )
    op.create_index('ix_payments_invoice_id', 'payments', ['invoice_id'])
    op.create_index('ix_payments_parent_id', 'payments', ['parent_id'])
    op.create_index('ix_payments_status', 'payments', ['status'])
    op.create_index('ix_payments_stripe_payment_intent_id', 'payments', ['stripe_payment_intent_id'])


def downgrade() -> None:
    op.drop_index('ix_payments_stripe_payment_intent_id', table_name='payments')
    op.drop_index('ix_payments_status', table_name='payments')
    op.drop_index('ix_payments_parent_id', table_name='payments')
    op.drop_index('ix_payments_invoice_id', table_name='payments')
    op.drop_table('payments')
    op.drop_index('ix_child_subsidies_is_active', table_name='child_subsidies')
    op.drop_index('ix_child_subsidies_child_id', table_name='child_subsidies')
    op.drop_table('child_subsidies')
    op.drop_table('billing_settings')
    op.drop_column('invoices', 'sent_at')
