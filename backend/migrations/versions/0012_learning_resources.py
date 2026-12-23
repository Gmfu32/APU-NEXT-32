"""Add staff-managed learning resources."""

from alembic import op
import sqlalchemy as sa


revision = "0012_learning_resources"
down_revision = "0011_web_search_exa_default"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_resources",
        sa.Column("id", sa.String(length=80), primary_key=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="Draft"),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_learning_resources_status", "learning_resources", ["status"])
    op.create_index("ix_learning_resources_created_by", "learning_resources", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_learning_resources_created_by", table_name="learning_resources")
    op.drop_index("ix_learning_resources_status", table_name="learning_resources")
    op.drop_table("learning_resources")
