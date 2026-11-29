from datetime import date
from decimal import Decimal
import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints


ExpensePeriod = Literal["year", "month", "week"]


def parse_expense_occurred_at_date(value: object) -> date:
    if value is None or value == "":
        raise ValueError("occurred_at is missing")
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("occurred_at must be a YYYY-MM-DD date string")
    return date.fromisoformat(value)


class ExpenseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    category: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    description: str = Field(default="", max_length=2000)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    occurred_at: Annotated[date, BeforeValidator(parse_expense_occurred_at_date)]


class ExpenseRead(ExpenseCreate):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    occurred_at: date
    id: int = Field(json_schema_extra={"readOnly": True})


class ExpenseTotal(BaseModel):
    period: ExpensePeriod
    start_date: date
    end_date: date
    total: Decimal
    count: int
