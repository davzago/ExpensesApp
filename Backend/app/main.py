from fastapi import FastAPI
import os
from contextlib import asynccontextmanager
from sqlmodel import SQLModel
from sqlalchemy import text

from .routers import account_router
from .routers import expence_router
from .routers.expenses import expenses_router
from .dependencies.engine import  engine
from .dependencies.migrations import migrate_expense_occurred_at_to_date

@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate_expense_occurred_at_to_date(engine)
    SQLModel.metadata.create_all(engine)
    yield
    # Shutdown code (if needed)

app = FastAPI(lifespan=lifespan, root_path=os.getenv("API_ROOT_PATH", ""))


@app.get("/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok"}


app.include_router(account_router)
app.include_router(expence_router)
app.include_router(expenses_router)
