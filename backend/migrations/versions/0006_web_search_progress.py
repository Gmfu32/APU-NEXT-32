"""Persist Web Search skills and actual pipeline progress."""

from alembic import op
import sqlalchemy as sa

revision = "0006_web_search_progress"
down_revision = "0005_web_search_runs"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "web_search_runs",
        sa.Column("skills", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "web_search_runs",
        sa.Column("stage", sa.String(length=30), nullable=False, server_default="queued"),
    )
    op.add_column(
        "web_search_runs",
        sa.Column("progress_events", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade():
    op.drop_column("web_search_runs", "progress_events")
    op.drop_column("web_search_runs", "stage")
    op.drop_column("web_search_runs", "skills")
