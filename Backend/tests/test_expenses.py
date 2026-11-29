import unittest
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import Date, Numeric, inspect, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine

from app.dependencies.session import get_session
from app.dto.expense import ExpenseCreate
from app.entity.expence import ExpenceModel
from app.entity.expense import Expense
from app.main import app
from app.routers.expenses import calculate_expense_period_bounds


class ExpensesApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        self.addCleanup(self.engine.dispose)

        def override_expense_session():
            with Session(self.engine) as session:
                yield session

        app.dependency_overrides[get_session] = override_expense_session
        self.addCleanup(app.dependency_overrides.pop, get_session)
        engine_patch = patch("app.main.engine", self.engine)
        engine_patch.start()
        self.addCleanup(engine_patch.stop)
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.payload = {
            "title": "  Groceries  ",
            "category": " Food ",
            "amount": "12.34",
            "occurred_at": "2024-06-12",
        }

    def test_create_list_delete_and_persistence_across_sessions(self):
        self.assertEqual(self.client.get("/expenses").json(), [])
        response = self.client.post("/expenses", json=self.payload)
        self.assertEqual(response.status_code, 201, response.text)
        expense = response.json()
        self.assertIsInstance(expense["id"], int)
        self.assertEqual(expense["title"], "Groceries")
        self.assertEqual(expense["category"], "Food")
        self.assertEqual(expense["description"], "")
        self.assertEqual(expense["amount"], "12.34")
        self.assertEqual(expense["occurred_at"], self.payload["occurred_at"])
        with Session(self.engine) as session:
            saved = session.get(Expense, expense["id"])
            self.assertEqual(saved.amount, Decimal("12.34"))
            self.assertEqual(saved.occurred_at, date(2024, 6, 12))
            self.assertIs(type(saved.occurred_at), date)
            self.assertEqual(session.scalars(select(ExpenceModel)).all(), [])
        self.assertEqual(self.client.get("/expenses").json(), [expense])
        response = self.client.delete(f"/expenses/{expense['id']}")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        with Session(self.engine) as session:
            self.assertIsNone(session.get(Expense, expense["id"]))
        self.assertEqual(self.client.get("/expenses").json(), [])
        self.assertEqual(self.client.delete(f"/expenses/{expense['id']}").status_code, 404)

    def test_listing_orders_date_then_id_descending(self):
        ids = []
        for occurred_at in (
            "2024-06-12", "2023-01-01", "2024-06-12"
        ):
            response = self.client.post("/expenses", json={**self.payload, "occurred_at": occurred_at})
            self.assertEqual(response.status_code, 201, response.text)
            ids.append(response.json()["id"])
        self.assertEqual(
            [expense["id"] for expense in self.client.get("/expenses").json()],
            [ids[2], ids[0], ids[1]],
        )

    def test_validation_rejects_invalid_amounts_and_labels(self):
        invalid_values = {
            "amount": [None, "", "-1", "0", "0.00", "1.001", "10000000000.00", "NaN", "Infinity"],
            "title": [None, "", " \t\n", "x" * 121],
            "category": [None, "", " \t\n", "x" * 51],
            "description": [None, "x" * 2001],
            "occurred_at": [
                None, "", "not-a-date", "2024-02-30", "2023-02-29", "0000-01-01",
                "20240612", "2024-6-12", "2024-06-1", "2024-W24-3",
                " 2024-06-12", "2024-06-12\n", 0, 1718150400, 1718150400.0, True,
                "2024-06-12T00:00:00", "2024-06-12T15:30:00", "2024-06-12 00:00:00",
            ],
        }
        for field, values in invalid_values.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    response = self.client.post("/expenses", json={**self.payload, field: value})
                    self.assertEqual(response.status_code, 422, response.text)
                    self.assertTrue(any(field in error["loc"] for error in response.json()["detail"]))
        self.assertEqual(self.client.get("/expenses").json(), [])

    def test_validation_rejects_missing_parameters_and_input_id(self):
        for field in ("title", "category", "amount", "occurred_at"):
            with self.subTest(field=field):
                payload = self.payload.copy()
                del payload[field]
                response = self.client.post("/expenses", json=payload)
                self.assertEqual(response.status_code, 422)
                self.assertIn(field, response.json()["detail"][0]["loc"])
        self.assertEqual(self.client.post("/expenses", json={**self.payload, "id": 42}).status_code, 422)
        self.assertEqual(self.client.post("/expenses", json=None).status_code, 422)

    def test_validation_rejects_timezone_aware_datetimes(self):
        for occurred_at in ("2024-06-12T12:00:00Z", "2024-06-12T12:00:00+00:00", "2024-06-12T12:00:00-05:00"):
            with self.subTest(occurred_at=occurred_at):
                response = self.client.post("/expenses", json={**self.payload, "occurred_at": occurred_at})
                self.assertEqual(response.status_code, 422, response.text)

    def test_create_dto_rejects_python_dates_and_datetimes(self):
        for value in (date(2024, 6, 12), datetime(2024, 6, 12)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ExpenseCreate.model_validate({**self.payload, "occurred_at": value})

    def test_date_storage_accepts_leap_day_and_date_limits(self):
        for value in ("2024-02-29", "0001-01-01", "9999-12-31"):
            with self.subTest(value=value):
                response = self.client.post("/expenses", json={**self.payload, "occurred_at": value})
                self.assertEqual(response.status_code, 201, response.text)
                self.assertEqual(response.json()["occurred_at"], value)

    def test_validation_accepts_field_limits_and_smallest_amount(self):
        for amount in ("0.01", "9999999999.99"):
            with self.subTest(amount=amount):
                response = self.client.post("/expenses", json={
                    **self.payload, "title": "x" * 120, "category": "x" * 50,
                    "description": "x" * 2000, "amount": amount,
                })
                self.assertEqual(response.status_code, 201, response.text)
                self.assertEqual(response.json()["amount"], amount)

    def test_totals_calendar_boundaries_and_iso_year_crossing(self):
        cases = (
            ("year", "2024-06-12", "2024-01-01", "2024-12-31", "2023-12-31", "2025-01-01"),
            ("month", "2024-02-15", "2024-02-01", "2024-02-29", "2024-01-31", "2024-03-01"),
            ("month", "2024-12-15", "2024-12-01", "2024-12-31", "2024-11-30", "2025-01-01"),
            ("week", "2024-06-12", "2024-06-10", "2024-06-16", "2024-06-09", "2024-06-17"),
            ("week", "2021-01-01", "2020-12-28", "2021-01-03", "2020-12-27", "2021-01-04"),
            ("week", "2018-12-31", "2018-12-31", "2019-01-06", "2018-12-30", "2019-01-07"),
        )
        for period, reference_date, start, end, before, after in cases:
            with self.subTest(period=period, date=reference_date):
                with Session(self.engine) as session:
                    for expense in session.scalars(select(Expense)):
                        session.delete(expense)
                    session.commit()
                for occurred_at, amount in (
                    (before, "100.00"), (start, "0.10"),
                    (end, "0.20"), (after, "200.00"),
                ):
                    response = self.client.post("/expenses", json={**self.payload, "occurred_at": occurred_at, "amount": amount})
                    self.assertEqual(response.status_code, 201, response.text)
                response = self.client.get("/expenses/total", params={"period": period, "date": reference_date})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json(), {
                    "period": period, "start_date": start, "end_date": end,
                    "total": "0.30", "count": 2,
                })

    def test_week_bounds_are_identical_for_monday_and_sunday(self):
        for reference_date in ("2020-12-28", "2021-01-03"):
            response = self.client.get("/expenses/total", params={"period": "week", "date": reference_date})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["start_date"], "2020-12-28")
            self.assertEqual(response.json()["end_date"], "2021-01-03")

    def test_empty_totals(self):
        for period in ("year", "month", "week"):
            response = self.client.get("/expenses/total", params={"period": period, "date": "2024-06-12"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["total"], "0.00")
            self.assertEqual(response.json()["count"], 0)

    def test_totals_reject_invalid_or_missing_period_and_date(self):
        for params in (
            {}, {"date": "2024-06-12"}, {"period": "year"},
            {"period": "day", "date": "2024-06-12"},
            *({"period": "year", "date": value} for value in (
                "", "invalid", "2024-02-30", "2023-02-29", "2024-6-1",
                "20240612", "2024-06-12T00:00:00", "0000-01-01",
            )),
            {"period": "week", "date": "9999-12-31"},
        ):
            with self.subTest(params=params):
                response = self.client.get("/expenses/total", params=params)
                self.assertEqual(response.status_code, 422, response.text)

    def test_totals_include_maximum_date_without_datetime_overflow(self):
        response = self.client.post("/expenses", json={**self.payload, "occurred_at": "9999-12-31"})
        self.assertEqual(response.status_code, 201, response.text)
        for period in ("year", "month"):
            with self.subTest(period=period):
                response = self.client.get("/expenses/total", params={"period": period, "date": "9999-12-31"})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["total"], "12.34")
                self.assertEqual(response.json()["count"], 1)

    def test_period_helper_identifies_missing_parameters(self):
        with self.assertRaisesRegex(ValueError, "period is missing"):
            calculate_expense_period_bounds(None, date(2024, 1, 1))
        with self.assertRaisesRegex(ValueError, "reference_date is missing"):
            calculate_expense_period_bounds("year", None)

    def test_new_table_has_decimal_precision_and_preserves_legacy_schema(self):
        columns = {column["name"]: column for column in inspect(self.engine).get_columns("expenses")}
        self.assertIsInstance(columns["occurred_at"]["type"], Date)
        self.assertIsInstance(columns["amount"]["type"], Numeric)
        self.assertEqual(columns["amount"]["type"].precision, 12)
        self.assertEqual(columns["amount"]["type"].scale, 2)
        legacy_columns = {column["name"] for column in inspect(self.engine).get_columns("t_expence")}
        self.assertEqual(legacy_columns, {"id", "username", "category", "exp_description", "exp_amount", "exp_date"})

    def test_legacy_routes_remain_registered(self):
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertIn("/expence/add", paths)
        self.assertIn("/account/create", paths)


if __name__ == "__main__":
    unittest.main()
