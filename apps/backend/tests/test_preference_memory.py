import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Order, Restaurant
from app.services.cart import set_cart_item
from app.services.orders import cancel_order, place_order, preview_order
from app.services.preference_memory import UsualView, find_usual
from app.services.profile import update_profile
from tests.test_cart_service import CHICKEN, CUSTARD, DOSA, IDLI, UPMA
from tests.test_catalogue_service import add_customer
from tests.test_orders_service import set_price


async def order(
    session: AsyncSession, customer_id: uuid.UUID, days_ago: int, dishes: dict[str, int]
) -> uuid.UUID:
    """Places an Order of `dishes`, dish id -> quantity, and moves it back in time."""
    for dish_id, quantity in dishes.items():
        await set_cart_item(session, customer_id, dish_id, quantity)
    preview = await preview_order(session, customer_id)
    placed = await place_order(
        session, customer_id, str(preview.confirmation_id), acknowledge_high_value=True
    )
    row = await session.get_one(Order, placed.order_id)
    row.placed_at = datetime.now(UTC) - timedelta(days=days_ago)
    await session.commit()
    return placed.order_id


@pytest.fixture
async def customer_id(session: AsyncSession, seed_restaurants) -> uuid.UUID:
    await seed_restaurants("R001", "R007")
    return await add_customer(session)


async def usual_dish(session: AsyncSession, customer_id: uuid.UUID) -> str:
    return (await find_usual(session, customer_id)).dish_id


async def test_a_customer_with_no_orders_has_no_usual(
    session: AsyncSession, customer_id: uuid.UUID
) -> None:
    assert await find_usual(session, customer_id) is None


async def test_one_order_is_enough(session: AsyncSession, customer_id: uuid.UUID) -> None:
    await order(session, customer_id, 1, {DOSA: 2})

    assert await find_usual(session, customer_id) == UsualView(
        dish_id=DOSA,
        dish_name="Mysore Masala Dosa",
        restaurant_name="Chaat Hub 1",
        price=343,
        quantity=2,
        order_count=1,
        reason_code=None,
    )


async def test_the_dish_in_the_most_orders_wins(
    session: AsyncSession, customer_id: uuid.UUID
) -> None:
    await order(session, customer_id, 3, {IDLI: 1})
    await order(session, customer_id, 2, {IDLI: 1})
    await order(session, customer_id, 1, {CUSTARD: 5})  # later, and more of it

    usual = await find_usual(session, customer_id)

    assert (usual.dish_id, usual.order_count) == (IDLI, 2)


async def test_the_latest_order_decides_a_tie(
    session: AsyncSession, customer_id: uuid.UUID
) -> None:
    await order(session, customer_id, 2, {DOSA: 1})
    await order(session, customer_id, 1, {IDLI: 1})  # the higher Dish id

    assert await usual_dish(session, customer_id) == IDLI


async def test_the_lower_dish_id_decides_a_tie_inside_one_order(
    session: AsyncSession, customer_id: uuid.UUID
) -> None:
    await order(session, customer_id, 1, {IDLI: 3, CHICKEN: 1})

    assert await usual_dish(session, customer_id) == CHICKEN


async def test_a_cancelled_order_does_not_count(
    session: AsyncSession, customer_id: uuid.UUID
) -> None:
    async def order_and_cancel(dishes: dict[str, int]) -> None:
        await cancel_order(session, customer_id, str(await order(session, customer_id, 0, dishes)))

    await order_and_cancel({IDLI: 1})
    assert await find_usual(session, customer_id) is None

    await order(session, customer_id, 1, {DOSA: 2})
    await order_and_cancel({IDLI: 1})
    await order_and_cancel({DOSA: 9})
    usual = await find_usual(session, customer_id)
    assert (usual.dish_id, usual.quantity, usual.order_count) == (DOSA, 2, 1)


async def test_the_quantity_is_that_of_the_latest_order(
    session: AsyncSession, customer_id: uuid.UUID
) -> None:
    # The latest Order is placed first, so the order of the rows cannot give the right answer.
    await order(session, customer_id, 1, {DOSA: 3})
    await order(session, customer_id, 5, {DOSA: 1})

    assert (await find_usual(session, customer_id)).quantity == 3


async def test_the_price_is_todays(session: AsyncSession, customer_id: uuid.UUID) -> None:
    await order(session, customer_id, 1, {DOSA: 1})
    await set_price(session, DOSA, 400)

    assert (await find_usual(session, customer_id)).price == 400


PUNE = {"city": "Pune", "area": "Camp", "street": "Flat 4"}


@pytest.mark.parametrize(
    ("dish_id", "changes", "reason_code"),
    [
        (UPMA, {"allergens": ["peanut"], "diet": "jain"}, None),  # it has gluten and tree_nut
        (UPMA, {"allergens": ["gluten"]}, "ALLERGEN_BLOCKED"),
        (CHICKEN, {"diet": "veg"}, "DIET_BLOCKED"),
        (UPMA, {"address": PUNE}, "OUTSIDE_CITY"),
    ],
)
async def test_a_changed_profile_can_block_the_usual(
    session: AsyncSession,
    customer_id: uuid.UUID,
    dish_id: str,
    changes: dict,
    reason_code: str | None,
) -> None:
    await order(session, customer_id, 1, {dish_id: 1})
    await update_profile(session, customer_id, changes)

    usual = await find_usual(session, customer_id)

    assert (usual.dish_id, usual.reason_code) == (dish_id, reason_code)


async def test_a_closed_restaurant_blocks_the_usual(
    session: AsyncSession, customer_id: uuid.UUID
) -> None:
    await order(session, customer_id, 1, {DOSA: 1})
    (await session.get_one(Restaurant, "R001")).is_open = False
    await session.commit()

    assert (await find_usual(session, customer_id)).reason_code == "RESTAURANT_CLOSED"


async def test_another_customers_orders_are_never_seen(
    session: AsyncSession, customer_id: uuid.UUID
) -> None:
    other_id = await add_customer(session)
    await order(session, other_id, 2, {IDLI: 1})
    await order(session, other_id, 1, {IDLI: 7})
    assert await find_usual(session, customer_id) is None

    await order(session, customer_id, 3, {DOSA: 1})
    assert await usual_dish(session, customer_id) == DOSA
    assert await usual_dish(session, other_id) == IDLI
