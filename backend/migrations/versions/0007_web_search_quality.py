"""Store filtered Web Search results for staff review."""

from alembic import op
import sqlalchemy as sa

revision = "0007_web_search_quality"
down_revision = "0006_web_search_progress"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "web_search_runs",
        sa.Column("filtered_out", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column("web_search_runs", sa.Column("fallback_used", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("web_search_runs", sa.Column("limit_reached", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("web_search_runs", sa.Column("date_window", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("web_search_runs", "date_window")
    op.drop_column("web_search_runs", "limit_reached")
    op.drop_column("web_search_runs", "fallback_used")
    op.drop_column("web_search_runs", "filtered_out")
