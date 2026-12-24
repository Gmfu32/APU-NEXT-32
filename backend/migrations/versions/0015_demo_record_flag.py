"""Flag sample (demo) records so they stay apart from real ones.

Adds an is_demo column (default false) to every table the seed scripts write to,
then marks the rows the seed scripts already added. Seed scripts use ids that
start with "demo-"; real records use random UUIDs, so no real row is marked.
"""

from alembic import op
import sqlalchemy as sa


revision = "0015_demo_record_flag"
down_revision = "0014_career_support_bookings"
branch_labels = None
depends_on = None

TABLES = (
    "accounts", "students", "opportunities", "matches", "student_applications",
    "career_support_slots", "career_support_bookings", "learning_resources",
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
