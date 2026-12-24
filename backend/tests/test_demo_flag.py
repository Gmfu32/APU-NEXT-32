import importlib.util
import tempfile
import unittest
import uuid
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app import main

MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0015_demo_record_flag.py"


def load_migration():
    spec = importlib.util.spec_from_file_location("demo_flag_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DemoFlagTests(unittest.TestCase):
    def test_every_seeded_table_has_the_flag_defaulting_to_real(self):
        for model in (main.Account, main.Student, main.OpportunityRecord, main.Match, main.StudentApplication,
                      main.CareerSupportSlot, main.CareerSupportBooking, main.LearningResource):
            column = model.__table__.columns["is_demo"]
            self.assertFalse(column.default.arg, model.__name__)
            self.assertIn(model.__tablename__, main.DEMO_FLAG_TABLES)

    def test_migration_marks_only_demo_ids(self):
        migration = load_migration()
        with tempfile.TemporaryDirectory() as folder:
            engine = sa.create_engine(f"sqlite:///{Path(folder) / 'old.db'}")
            with engine.begin() as connection:
                for table in migration.TABLES:
                    connection.exec_driver_sql(f"CREATE TABLE {table} (id VARCHAR(200) PRIMARY KEY)")
                real_id = str(uuid.uuid4())
                connection.exec_driver_sql(f"INSERT INTO accounts (id) VALUES ('{real_id}'), ('demo-dash-student-1'), ('demo-peer-1')")
                migration.op = Operations(MigrationContext.configure(connection))
                migration.upgrade()
                migration.upgrade()  # running it twice is harmless
                rows = dict(connection.exec_driver_sql("SELECT id, is_demo FROM accounts").fetchall())
            engine.dispose()
        self.assertEqual(rows, {real_id: 0, "demo-dash-student-1": 1, "demo-peer-1": 1})


if __name__ == "__main__":
    unittest.main()
