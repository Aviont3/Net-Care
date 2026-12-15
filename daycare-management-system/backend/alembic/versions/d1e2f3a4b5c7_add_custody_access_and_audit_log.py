"""custody-first access (#26): child_parents access level, session revocation, audit_log

Revision ID: d1e2f3a4b5c7
Revises: c9d0e1f2a3b4
Create Date: 2026-12-15 06:30:00.000000

Note: billing PR 68 also chains on c9d0e1f2a3b4. Whichever merges second must
set its down_revision to the other's revision id so there is one head.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'd1e2f3a4b5c7'
down_revision: Union[str, None] = 'c9d0e1f2a3b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('child_parents', sa.Column('access_level', sa.String(length=20), nullable=False, server_default='full'))
    op.add_column('child_parents', sa.Column('custody_notes', sa.Text(), nullable=True))
    op.add_column('child_parents', sa.Column('court_order_reference', sa.String(length=255), nullable=True))
    op.create_index('ix_child_parents_access_level', 'child_parents', ['access_level'])

    op.add_column('users', sa.Column('sessions_valid_after', sa.DateTime(), nullable=True))

    op.create_table(
        'audit_log',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('actor_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('entity_type', sa.String(length=50), nullable=False),
        sa.Column('entity_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('child_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('children.id'), nullable=True),
        sa.Column('old_value', sa.Text(), nullable=True),
        sa.Column('new_value', sa.Text(), nullable=True),
        sa.Column('reason', sa.Text(), nullable=False),
    )
    for col in ('actor_id', 'action', 'entity_type', 'entity_id', 'child_id'):
        op.create_index(f'ix_audit_log_{col}', 'audit_log', [col])


def downgrade() -> None:
    for col in ('actor_id', 'action', 'entity_type', 'entity_id', 'child_id'):
        op.drop_index(f'ix_audit_log_{col}', table_name='audit_log')
    op.drop_table('audit_log')
    op.drop_column('users', 'sessions_valid_after')
    op.drop_index('ix_child_parents_access_level', table_name='child_parents')
    op.drop_column('child_parents', 'court_order_reference')
    op.drop_column('child_parents', 'custody_notes')
    op.drop_column('child_parents', 'access_level')
