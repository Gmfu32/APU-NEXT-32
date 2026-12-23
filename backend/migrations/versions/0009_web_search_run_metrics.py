"""Store page-content fetch usage for Web Search run summaries."""

from alembic import op
import sqlalchemy as sa

revision = "0009_web_search_run_metrics"
down_revision = "0008_web_search_provider"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "web_search_runs",
        sa.Column("content_fetches_used", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_column("web_search_runs", "content_fetches_used")
