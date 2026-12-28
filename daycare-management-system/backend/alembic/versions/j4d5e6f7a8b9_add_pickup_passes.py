"""add pickup passes: a parent's signature for someone else to pick up

Revision ID: j4d5e6f7a8b9
Revises: i3c4d5e6f7a8
Create Date: 2026-12-22 21:40:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'j4d5e6f7a8b9'
down_revision: Union[str, None] = 'i3c4d5e6f7a8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        'pickup_passes',
        sa.Column('id', UUID, primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('batch_id', UUID, nullable=False),
        sa.Column('child_id', UUID, sa.ForeignKey('children.id'), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('person_name', sa.String(255), nullable=False),
        sa.Column('person_relationship', sa.String(100)),
        sa.Column('person_phone', sa.String(20)),
        sa.Column('note', sa.Text()),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.Column('pickup_code', sa.String(6)),
        sa.Column('requested_by', UUID, sa.ForeignKey('users.id')),
        sa.Column('signed_by_user_id', UUID, sa.ForeignKey('users.id')),
        sa.Column('signed_by_parent_id', UUID, sa.ForeignKey('parents.id')),
        sa.Column('signed_name', sa.String(255)),
        sa.Column('signature_strokes', sa.JSON()),
        sa.Column('signed_at', sa.DateTime()),
        sa.Column('ended_at', sa.DateTime()),
    )
    for col in ('batch_id', 'child_id', 'status', 'end_date', 'pickup_code'):
        op.create_index(f'ix_pickup_passes_{col}', 'pickup_passes', [col])

    op.add_column('attendance', sa.Column('pickup_pass_id', UUID))
    op.create_foreign_key('fk_attendance_pickup_pass', 'attendance', 'pickup_passes', ['pickup_pass_id'], ['id'])
    op.add_column('attendance', sa.Column('pickup_id_check', sa.String(20)))
    op.add_column('attendance', sa.Column('pickup_left_by', sa.String(20)))
    op.add_column('attendance', sa.Column('pickup_override_reason', sa.Text()))


def downgrade() -> None:
    op.drop_column('attendance', 'pickup_override_reason')
    op.drop_column('attendance', 'pickup_left_by')
    op.drop_column('attendance', 'pickup_id_check')
    op.drop_constraint('fk_attendance_pickup_pass', 'attendance', type_='foreignkey')
    op.drop_column('attendance', 'pickup_pass_id')
    for col in ('pickup_code', 'end_date', 'status', 'child_id', 'batch_id'):
        op.drop_index(f'ix_pickup_passes_{col}', table_name='pickup_passes')
    op.drop_table('pickup_passes')
