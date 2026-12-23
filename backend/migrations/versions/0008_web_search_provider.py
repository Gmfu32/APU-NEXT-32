"""Record Web Search provider, raw results, and estimated provider cost."""

from alembic import op
import sqlalchemy as sa

revision = "0008_web_search_provider"
down_revision = "0007_web_search_quality"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("web_search_runs", sa.Column("provider", sa.String(length=20), nullable=False, server_default="exa"))
    op.add_column("web_search_runs", sa.Column("estimated_cost", sa.Float(), nullable=True))
    op.add_column("web_search_runs", sa.Column("raw_results", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))


def downgrade():
    op.drop_column("web_search_runs", "raw_results")
    op.drop_column("web_search_runs", "estimated_cost")
    op.drop_column("web_search_runs", "provider")
