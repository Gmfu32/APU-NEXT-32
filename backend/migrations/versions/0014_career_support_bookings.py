"""Add Career Support time slots and bookings."""

from alembic import op
import sqlalchemy as sa


revision = "0014_career_support_bookings"
down_revision = "0013_learning_resource_discovery_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The API also creates these tables on startup, so skip any that already exist.
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "career_support_slots" not in existing:
        _create_slots()
    if "career_support_bookings" not in existing:
        _create_bookings()


def _create_slots() -> None:
    op.create_table(
        "career_support_slots",
        sa.Column("id", sa.String(length=80), primary_key=True),
        sa.Column("staff_id", sa.String(length=80), nullable=False),
        sa.Column("service", sa.String(length=30), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("mode", sa.String(length=20), nullable=False, server_default="In person"),
        sa.Column("location", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_career_support_slots_staff_id", "career_support_slots", ["staff_id"])
    op.create_index("ix_career_support_slots_service", "career_support_slots", ["service"])
    op.create_index("ix_career_support_slots_starts_at", "career_support_slots", ["starts_at"])
    op.create_index("ix_career_support_slots_status", "career_support_slots", ["status"])


def _create_bookings() -> None:
    op.create_table(
        "career_support_bookings",
        sa.Column("id", sa.String(length=80), primary_key=True),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("requester_id", sa.String(length=80), nullable=False),
        sa.Column("recipient_id", sa.String(length=80), nullable=True),
        sa.Column("staff_id", sa.String(length=80), nullable=True),
        sa.Column("slot_id", sa.String(length=80), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    for column in ("kind", "provider", "requester_id", "recipient_id", "slot_id", "status"):
        op.create_index(f"ix_career_support_bookings_{column}", "career_support_bookings", [column])


def downgrade() -> None:
    for column in ("kind", "provider", "requester_id", "recipient_id", "slot_id", "status"):
        op.drop_index(f"ix_career_support_bookings_{column}", table_name="career_support_bookings")
    op.drop_table("career_support_bookings")
    for column in ("status", "starts_at", "service", "staff_id"):
        op.drop_index(f"ix_career_support_slots_{column}", table_name="career_support_slots")
    op.drop_table("career_support_slots")
