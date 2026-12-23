"""Load the organisers' dataset into the database. Safe to run again: rows are overwritten.

From the repo root:  uv run --directory apps/backend python -m scripts.seed
"""

import asyncio
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_engine
from app.models import Dish, Restaurant

DATA_FOLDER = Path(__file__).parents[3] / "data"


async def insert_or_overwrite(
    session: AsyncSession, model: type[Restaurant] | type[Dish], rows: list[dict]
) -> None:
    statement = insert(model)
    # `excluded` is Postgres's name for the new row that clashed with an existing id.
    new_values = {
        column.name: statement.excluded[column.name]
        for column in model.__table__.columns
        if column.name != "id"
    }
    statement = statement.on_conflict_do_update(index_elements=["id"], set_=new_values)
    await session.execute(statement, rows)


async def seed(session: AsyncSession, restaurants: list[dict], dishes: list[dict]) -> None:
    await insert_or_overwrite(session, Restaurant, restaurants)  # first: a Dish points to one
    await insert_or_overwrite(session, Dish, dishes)


def read_rows(file_name: str) -> list[dict]:
    return json.loads((DATA_FOLDER / file_name).read_text(encoding="utf-8"))


async def main() -> None:
    engine = get_engine()
    print(f"Database host: {engine.url.host}")

    # begin() commits at the end of the block. After an error it saves nothing.
    async with AsyncSession(engine) as session, session.begin():
        await seed(session, read_rows("restaurants.json"), read_rows("dishes.json"))
        restaurant_count = await session.scalar(select(func.count()).select_from(Restaurant))
        dish_count = await session.scalar(select(func.count()).select_from(Dish))
    await engine.dispose()

    print(f"Seeded: {restaurant_count} Restaurants, {dish_count} Dishes")


if __name__ == "__main__":
    asyncio.run(main())
