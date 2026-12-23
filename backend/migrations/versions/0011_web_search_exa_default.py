"""Make Exa the only default source for new web-search runs."""

from alembic import op
import sqlalchemy as sa


revision = "0011_web_search_exa_default"
down_revision = "0010_web_search_processed_count"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("web_search_runs") as batch_op:
        batch_op.alter_column("provider", existing_type=sa.String(length=20), server_default="exa")


def downgrade() -> None:
    with op.batch_alter_table("web_search_runs") as batch_op:
        batch_op.alter_column("provider", existing_type=sa.String(length=20), server_default="legacy_search")
