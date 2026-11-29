# Backend

Run from this directory with Python 3.10+:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m unittest discover -s tests -v
```

Tests use an isolated in-memory SQLite database with `StaticPool`, override
`get_session`, and patch the application's startup engine. They do not connect
to PostgreSQL or modify persisted data.

## Expenses API

- `POST /expenses`: creates an expense (201). Required fields: `title`, `category`,
  positive `amount` (up to 12 digits, including 2 decimal places), and `occurred_at`.
  Optional `description` defaults to `""`. `id` is generated, not accepted as input.
- `GET /expenses`: lists expenses by `occurred_at DESC, id DESC`.
- `DELETE /expenses/{id}`: returns 204, or 404 when not found.
- `GET /expenses/total?period=year|month|week&date=YYYY-MM-DD`: returns
  `period`, inclusive `start_date`/`end_date`, decimal string `total`, and `count`.
  The date is required; years/months are calendar periods and weeks run Monday
  through Sunday, including across year boundaries. Invalid inputs return 422.

Titles and categories are trimmed and must contain 1–120 and 1–50 characters
respectively. Descriptions are limited to 2000 characters. `occurred_at` is a
calendar date, accepted and returned only as a `YYYY-MM-DD` string (for example,
`"2024-06-12"`). Datetimes, including midnight and timezone-aware values, numeric
timestamps, compact dates, and invalid calendar dates are rejected with 422.
Totals compare stored dates against both inclusive boundaries, without time or
timezone conversion. Monetary responses serialize decimals as strings.

Application startup creates the `expenses` table (including `NUMERIC(12,2)` and
an indexed SQL `DATE` column for `occurred_at`) if missing. Before `create_all`,
an explicit migration inspects PostgreSQL's existing `expenses` table. Only if
`occurred_at` is a timestamp does it execute, in a transaction:

```sql
ALTER TABLE expenses ALTER COLUMN occurred_at TYPE DATE USING occurred_at::date;
```

This preserves records and their calendar dates, deliberately discarding the
time of day. Repeated startups skip the conversion once the column is `DATE`;
missing tables are left for `create_all`. Back up persisted data before upgrading:
the discarded times cannot be recovered, and the ALTER may lock/rewrite the table.
The database user needs permission to alter this table; migration failures stop
startup rather than silently running with the old schema. Existing SQLite
timestamp schemas are not migrated. Migration safety and startup ordering are
tested with mocks; the suite does not execute the ALTER against live PostgreSQL.

No existing `t_expence` columns or data are changed or migrated. Existing database environment settings and
legacy routers remain unchanged. Start with `uvicorn app.main:app` after setting
`DATABASE_URL` or the existing `POSTGRES_*` variables. No authentication is added;
these endpoints follow the existing application's unauthenticated access model.
