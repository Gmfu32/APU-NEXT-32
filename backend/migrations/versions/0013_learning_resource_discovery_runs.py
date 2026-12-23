"""Store Learning Resources external discovery runs for diagnostics."""

from alembic import op
import sqlalchemy as sa


revision = "0013_learning_resource_discovery_runs"
down_revision = "0012_learning_resources"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_resource_discovery_runs",
        sa.Column("id", sa.String(length=80), primary_key=True),
        sa.Column("actor_id", sa.String(length=80), nullable=False),
        sa.Column("programme", sa.String(length=100), nullable=False),
        sa.Column("location", sa.String(length=100), nullable=False),
        sa.Column("topic", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("queries", sa.JSON(), nullable=False),
        sa.Column("category_attempts", sa.JSON(), nullable=False),
        sa.Column("raw_results", sa.JSON(), nullable=False),
        sa.Column("filtered_out", sa.JSON(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_learning_resource_discovery_runs_actor_id", "learning_resource_discovery_runs", ["actor_id"])
    op.create_index("ix_learning_resource_discovery_runs_started_at", "learning_resource_discovery_runs", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_learning_resource_discovery_runs_started_at", table_name="learning_resource_discovery_runs")
    op.drop_index("ix_learning_resource_discovery_runs_actor_id", table_name="learning_resource_discovery_runs")
    op.drop_table("learning_resource_discovery_runs")
