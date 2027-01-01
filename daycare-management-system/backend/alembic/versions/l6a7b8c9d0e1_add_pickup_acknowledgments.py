"""add pickup acknowledgment records

Revision ID: l6a7b8c9d0e1
Revises: k5e6f7a8b9c0
Create Date: 2027-01-01 06:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "l6a7b8c9d0e1"
down_revision: Union[str, None] = "k5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "attendance_acknowledgments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("attendance_id", UUID, sa.ForeignKey("attendance.id", name="fk_ack_attendance", ondelete="RESTRICT"), nullable=False),
        sa.Column("child_id", UUID, sa.ForeignKey("children.id"), nullable=False),
        sa.Column("event", sa.String(20), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("strokes", sa.JSON()),
        sa.Column("typed_initials", sa.String(12)),
        sa.Column("person_name", sa.String(255), nullable=False),
        sa.Column("person_relationship", sa.String(100)),
        sa.Column("guardian_id", UUID, sa.ForeignKey("parents.id")),
        sa.Column("pickup_pass_id", UUID, sa.ForeignKey("pickup_passes.id")),
        sa.Column("authorization", sa.String(20), nullable=False),
        sa.Column("id_check", sa.String(20)),
        sa.Column("left_by", sa.String(20)),
        sa.Column("staff_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("staff_name", sa.String(255), nullable=False),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.Column("source", sa.String(30)),
        sa.Column("device_id", sa.String(64)),
        sa.Column("device_label", sa.String(80)),
        sa.Column("user_agent", sa.String(255)),
        sa.Column("override_reason", sa.String(40)),
        sa.Column("override_note", sa.Text()),
        sa.Column("override_staff_id", UUID, sa.ForeignKey("users.id")),
        sa.Column("statement_version", sa.String(20), nullable=False),
        sa.Column("group_id", UUID),
        sa.UniqueConstraint("attendance_id", "event", name="uq_ack_attendance_event"),
    )
    op.create_index("ix_attendance_acknowledgments_attendance_id", "attendance_acknowledgments", ["attendance_id"])
    op.create_index("ix_attendance_acknowledgments_child_id", "attendance_acknowledgments", ["child_id"])
    op.create_index("ix_attendance_acknowledgments_group_id", "attendance_acknowledgments", ["group_id"])


def downgrade() -> None:
    op.drop_index("ix_attendance_acknowledgments_group_id", table_name="attendance_acknowledgments")
    op.drop_index("ix_attendance_acknowledgments_child_id", table_name="attendance_acknowledgments")
    op.drop_index("ix_attendance_acknowledgments_attendance_id", table_name="attendance_acknowledgments")
    op.drop_table("attendance_acknowledgments")
