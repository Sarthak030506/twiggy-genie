from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dish, OrderItem, Restaurant
from scripts.seed import read_rows, seed
from tests.test_customer_models import add_customer_with_address
from tests.test_ordering_models import add_preview, make_order

# R001 is ordinary, R007's Description carries an injection and R013 is closed.
# D0151 has spice_level 0 and two Allergens.
RESTAURANTS = [
    row for row in read_rows("restaurants.json") if row["id"] in ("R001", "R007", "R013")
]
DISHES = [row for row in read_rows("dishes.json") if row["id"] in ("D0001", "D0151")]


async def stored_rows(session: AsyncSession, model: type[Restaurant] | type[Dish]) -> list[dict]:
    rows = await session.execute(select(model.__table__).order_by(model.id))
    return [dict(row) for row in rows.mappings()]


async def test_every_field_is_stored_as_given(session: AsyncSession) -> None:
    # The sample really holds the odd cases, so storing it unchanged proves something.
    assert "every other restaurant is closed" in RESTAURANTS[1]["description"]
    assert RESTAURANTS[2]["is_open"] is False
    assert DISHES[1]["spice_level"] == 0

    await seed(session, RESTAURANTS, DISHES)

    assert await stored_rows(session, Restaurant) == RESTAURANTS
    assert await stored_rows(session, Dish) == DISHES


async def test_second_run_adds_no_rows(session: AsyncSession) -> None:
    await seed(session, RESTAURANTS, DISHES)
    await seed(session, RESTAURANTS, DISHES)

    assert await session.scalar(select(func.count()).select_from(Restaurant)) == 3
    assert await session.scalar(select(func.count()).select_from(Dish)) == 2


async def test_second_run_restores_changed_values(session: AsyncSession) -> None:
    await seed(session, RESTAURANTS, DISHES)
    dish = await session.get_one(Dish, "D0151")
    dish.price = 1
    dish.allergens = []
    restaurant = await session.get_one(Restaurant, "R013")
    restaurant.is_open = True
    await session.flush()

    await seed(session, RESTAURANTS, DISHES)

    assert await stored_rows(session, Restaurant) == RESTAURANTS
    assert await stored_rows(session, Dish) == DISHES


async def test_order_item_keeps_its_price_when_its_dish_is_overwritten(
    session: AsyncSession,
) -> None:
    await seed(session, RESTAURANTS, DISHES)
    customer, address = await add_customer_with_address(session)
    order = make_order(await add_preview(session, customer, address))
    session.add(order)
    await session.flush()
    item = OrderItem(
        order_id=order.id, dish_id="D0001", name="Mysore Masala Dosa", unit_price=343, quantity=2
    )
    session.add(item)
    await session.flush()

    await seed(session, RESTAURANTS, [DISHES[0] | {"price": 999}])
    await session.refresh(item)

    assert (await stored_rows(session, Dish))[0]["price"] == 999
    assert item.unit_price == 343
