"""Store the actual number of discovery results processed by a run."""

from alembic import op
import sqlalchemy as sa


revision = "0010_web_search_processed_count"
down_revision = "0009_web_search_run_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "web_search_runs",
        sa.Column("processed_result_count", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("web_search_runs", "processed_result_count")
