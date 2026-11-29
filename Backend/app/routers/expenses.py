from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response, status
from sqlalchemy import func, select

from ..dependencies.session import session
from ..dto.expense import ExpenseCreate, ExpensePeriod, ExpenseRead, ExpenseTotal
from ..entity.expense import Expense


expenses_router = APIRouter(prefix="/expenses", tags=["expenses"])


@expenses_router.get("", response_model=list[ExpenseRead])
def list_expenses(session: session):
    if session is None:
        raise ValueError("session is missing")
    return session.scalars(
        select(Expense).order_by(Expense.occurred_at.desc(), Expense.id.desc())
    ).all()


@expenses_router.post("", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
def create_expense(expense: ExpenseCreate, session: session):
    if expense is None:
        raise ValueError("expense is missing")
    if session is None:
        raise ValueError("session is missing")
    db_expense = Expense.model_validate(expense)
    session.add(db_expense)
    session.commit()
    session.refresh(db_expense)
    return db_expense


def calculate_expense_period_bounds(period: ExpensePeriod, reference_date: date):
    if not period:
        raise ValueError("period is missing")
    if not reference_date:
        raise ValueError("reference_date is missing")
    if period == "year":
        start_date = reference_date.replace(month=1, day=1)
        end_date = reference_date.replace(month=12, day=31)
    elif period == "month":
        start_date = reference_date.replace(day=1)
        end_date = reference_date.replace(
            day=monthrange(reference_date.year, reference_date.month)[1]
        )
    elif period == "week":
        start_date = reference_date - timedelta(days=reference_date.weekday())
        end_date = start_date + timedelta(days=6)
    else:
        raise ValueError("period must be year, month, or week")
    return start_date, end_date


@expenses_router.get("/total", response_model=ExpenseTotal)
def get_expense_total(
    period: ExpensePeriod,
    reference_date: Annotated[str, Query(alias="date", pattern=r"^\d{4}-\d{2}-\d{2}$")],
    session: session,
):
    if session is None:
        raise ValueError("session is missing")
    if not reference_date:
        raise HTTPException(status_code=422, detail="date is missing")
    try:
        start_date, end_date = calculate_expense_period_bounds(
            period, date.fromisoformat(reference_date)
        )
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail="date is invalid or period is out of range") from exc

    total, count = session.execute(
        select(func.sum(Expense.amount), func.count(Expense.id)).where(
            Expense.occurred_at >= start_date,
            Expense.occurred_at <= end_date,
        )
    ).one()
    return ExpenseTotal(
        period=period,
        start_date=start_date,
        end_date=end_date,
        total=(total if total is not None else Decimal("0")).quantize(Decimal("0.01")),
        count=count,
    )


@expenses_router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(expense_id: Annotated[int, Path()], session: session):
    if expense_id is None:
        raise ValueError("expense_id is missing")
    if session is None:
        raise ValueError("session is missing")
    expense = session.get(Expense, expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Expense not found")
    session.delete(expense)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
