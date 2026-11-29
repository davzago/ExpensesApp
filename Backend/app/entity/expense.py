from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Column, Date, Numeric
from sqlmodel import Field, SQLModel


class Expense(SQLModel, table=True):
    __tablename__ = "expenses"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_expenses_positive_amount"),)

    id: int | None = Field(default=None, primary_key=True)
    title: str = Field(max_length=120)
    category: str = Field(max_length=50)
    description: str = Field(default="", max_length=2000)
    amount: Decimal = Field(sa_column=Column(Numeric(12, 2), nullable=False))
    occurred_at: date = Field(
        sa_column=Column(Date(), nullable=False, index=True)
    )
