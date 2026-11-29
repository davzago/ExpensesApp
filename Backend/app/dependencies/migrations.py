from sqlalchemy import DateTime, inspect, text
from sqlalchemy.engine import Engine


def migrate_expense_occurred_at_to_date(engine: Engine) -> None:
    if engine is None:
        raise ValueError("engine is missing")
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as connection:
        inspector = inspect(connection)
        if not inspector.has_table("expenses"):
            return
        for column in inspector.get_columns("expenses"):
            if column["name"] == "occurred_at" and isinstance(column["type"], DateTime):
                connection.execute(text(
                    "ALTER TABLE expenses ALTER COLUMN occurred_at "
                    "TYPE DATE USING occurred_at::date"
                ))
                return
