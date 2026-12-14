"""add parents.checkin_code for QR check-in (#34)

Revision ID: a5c6d7e8f9b0
Revises: f4b5c6d7e8a9
Create Date: 2026-12-14 16:00:00.000000

Codes are generated on first use (parent portal) or by an admin rotate.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'a5c6d7e8f9b0'
down_revision: Union[str, None] = 'f4b5c6d7e8a9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('parents', sa.Column('checkin_code', sa.String(64), nullable=True))
    op.create_index('ix_parents_checkin_code', 'parents', ['checkin_code'], unique=True)


def downgrade() -> None:
    op.drop_index('ix_parents_checkin_code', table_name='parents')
    op.drop_column('parents', 'checkin_code')
