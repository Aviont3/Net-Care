"""add regular or occasional pickup frequency

Revision ID: m7b8c9d0e1f2
Revises: l6a7b8c9d0e1
Create Date: 2027-01-01 07:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "m7b8c9d0e1f2"
down_revision: Union[str, None] = "l6a7b8c9d0e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "pickup_passes",
        sa.Column("pickup_frequency", sa.String(20), nullable=False, server_default="occasional"),
    )


def downgrade() -> None:
    op.drop_column("pickup_passes", "pickup_frequency")
