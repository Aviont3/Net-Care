"""add CACFP Phase 3 — cacfp_monthly_claims table

Revision ID: d2f3a4b5c6e7
Revises: c1e2f3a4b5d6
Create Date: 2026-07-02 17:10:00.000000

Reconstructed: Phase 4 (e3a4b5c6d7f8) already pointed at this revision,
but the file was never committed. Mirrors app.models.cacfp.CACFPMonthlyClaim.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'd2f3a4b5c6e7'
down_revision: Union[str, None] = 'c1e2f3a4b5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'cacfp_monthly_claims',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('claim_month', sa.Integer(), nullable=False),
        sa.Column('claim_year', sa.Integer(), nullable=False),
        sa.Column('operating_days', sa.Integer(), nullable=False),
        sa.Column('total_attendance', sa.Integer(), nullable=False),
        sa.Column('breakfast_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('lunch_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('supper_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('snack_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('free_enrolled', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('reduced_enrolled', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('paid_enrolled', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('total_reimbursement', sa.Numeric(10, 2), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='draft'),
        sa.Column('submitted_at', sa.DateTime(), nullable=True),
        sa.Column('submitted_by', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_cacfp_monthly_claims_status', 'cacfp_monthly_claims', ['status'])
    op.create_index('ix_cacfp_monthly_claims_period', 'cacfp_monthly_claims', ['claim_year', 'claim_month'])


def downgrade() -> None:
    op.drop_index('ix_cacfp_monthly_claims_period', table_name='cacfp_monthly_claims')
    op.drop_index('ix_cacfp_monthly_claims_status', table_name='cacfp_monthly_claims')
    op.drop_table('cacfp_monthly_claims')
