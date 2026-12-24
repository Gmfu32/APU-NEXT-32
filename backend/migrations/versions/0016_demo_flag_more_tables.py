"""Flag demo records in the tables the demo world also fills.

The demo world (scripts/seed_demo_world.py) adds internship reports and their
files, listing approval history, and community posts and messages. Like
migration 0015, this adds an is_demo column (default false) to each of those
tables so --remove can find them and real records are never mixed up with them.
"""

from alembic import op
import sqlalchemy as sa


revision = "0016_demo_flag_more_tables"
down_revision = "0015_demo_record_flag"
branch_labels = None
depends_on = None

TABLES = (
    "approval_history", "internship_reports", "internship_report_files",
    "community_posts", "community_messages",
)


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())
    for table in TABLES:
        if table not in existing:
            continue
        if "is_demo" not in {column["name"] for column in inspector.get_columns(table)}:
            op.add_column(table, sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()))
            op.create_index(f"ix_{table}_is_demo", table, ["is_demo"])
        op.execute(sa.text(f"UPDATE {table} SET is_demo = :flag WHERE id LIKE 'demo-%'").bindparams(flag=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing = set(inspector.get_table_names())
    for table in TABLES:
        if table in existing and "is_demo" in {column["name"] for column in inspector.get_columns(table)}:
            op.drop_index(f"ix_{table}_is_demo", table_name=table)
            op.drop_column(table, "is_demo")
