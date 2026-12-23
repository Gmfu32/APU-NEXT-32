"""Record staff Web Search discovery runs."""

from alembic import op
import sqlalchemy as sa

revision = "0005_web_search_runs"
down_revision = "0004_student_cv_storage"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "web_search_runs",
        sa.Column("id", sa.String(length=80), primary_key=True),
        sa.Column("actor_id", sa.String(length=80), nullable=False),
        sa.Column("program", sa.String(length=100), nullable=False),
        sa.Column("location", sa.String(length=100), nullable=False),
        sa.Column("queries", sa.JSON(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("search_result_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_result_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("imported_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_web_search_runs_actor_id", "web_search_runs", ["actor_id"])
    op.create_index("ix_web_search_runs_started_at", "web_search_runs", ["started_at"])


def downgrade():
    op.drop_index("ix_web_search_runs_started_at", table_name="web_search_runs")
    op.drop_index("ix_web_search_runs_actor_id", table_name="web_search_runs")
    op.drop_table("web_search_runs")
