import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import Date, DateTime

from app.dependencies.migrations import migrate_expense_occurred_at_to_date
from app.main import app


class ExpenseDateMigrationTests(unittest.TestCase):
    def setUp(self):
        self.engine = MagicMock()
        self.engine.dialect.name = "postgresql"
        self.connection = self.engine.begin.return_value.__enter__.return_value
        inspector_patch = patch("app.dependencies.migrations.inspect")
        self.inspect = inspector_patch.start()
        self.addCleanup(inspector_patch.stop)
        self.inspector = self.inspect.return_value
        self.inspector.has_table.return_value = True

    def test_migration_identifies_missing_engine(self):
        with self.assertRaisesRegex(ValueError, "engine is missing"):
            migrate_expense_occurred_at_to_date(None)

    def test_non_postgres_dialects_are_not_inspected_or_modified(self):
        self.engine.dialect.name = "sqlite"
        migrate_expense_occurred_at_to_date(self.engine)
        self.inspect.assert_not_called()
        self.engine.begin.assert_not_called()

    def test_missing_table_is_not_modified(self):
        self.inspector.has_table.return_value = False
        migrate_expense_occurred_at_to_date(self.engine)
        self.inspector.has_table.assert_called_once_with("expenses")
        self.inspector.get_columns.assert_not_called()
        self.connection.execute.assert_not_called()

    def test_timestamp_conversion_preserves_calendar_date_and_is_repeatable(self):
        self.inspector.get_columns.side_effect = [
            [{"name": "occurred_at", "type": DateTime(timezone=False)}],
            [{"name": "occurred_at", "type": Date()}],
        ]
        migrate_expense_occurred_at_to_date(self.engine)
        migrate_expense_occurred_at_to_date(self.engine)
        self.inspect.assert_called_with(self.connection)
        self.assertEqual(self.connection.execute.call_count, 1)
        statement = self.connection.execute.call_args.args[0]
        self.assertEqual(str(statement),
                         "ALTER TABLE expenses ALTER COLUMN occurred_at TYPE DATE USING occurred_at::date")
        self.engine.begin.return_value.__exit__.assert_called_with(None, None, None)

    def test_date_or_unrelated_timestamp_columns_are_not_modified(self):
        self.inspector.get_columns.return_value = [
            {"name": "occurred_at", "type": Date()},
            {"name": "created_at", "type": DateTime()},
        ]
        migrate_expense_occurred_at_to_date(self.engine)
        self.connection.execute.assert_not_called()

    def test_startup_migrates_before_creating_tables(self):
        calls = MagicMock()
        with patch("app.main.engine", self.engine), patch(
            "app.main.migrate_expense_occurred_at_to_date", calls.migrate
        ), patch("app.main.SQLModel.metadata.create_all", calls.create_all):
            with TestClient(app):
                pass
        self.assertEqual([call[0] for call in calls.mock_calls], ["migrate", "create_all"])
        calls.migrate.assert_called_once_with(self.engine)
        calls.create_all.assert_called_once_with(self.engine)


if __name__ == "__main__":
    unittest.main()
