import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dish, OrderPreview
from app.services.cart import set_cart_item, view_cart
from app.services.guardrails import RefusedError
from app.services.orders import preview_order
from app.services.profile import get_profile, update_profile
from tests.test_cart_service import DOSA, IDLI, LEMON_RICE
from tests.test_catalogue_service import add_customer


async def fill_cart(session: AsyncSession, **profile) -> uuid.UUID:
    """A Customer with 2 Dosas and 1 Idli in their Cart: Rs 972, 51 minutes. Needs R001."""
    customer_id = await add_customer(session, **profile)
    await set_cart_item(session, customer_id, DOSA, 2)
    await set_cart_item(session, customer_id, IDLI, 1)
    return customer_id


async def set_price(session: AsyncSession, dish_id: str, price: int) -> None:
    (await session.get_one(Dish, dish_id)).price = price
    await session.commit()


async def count(session: AsyncSession, table: type) -> int:
    return await session.scalar(select(func.count()).select_from(table))


# The Order Preview


async def test_preview_matches_the_cart_and_is_saved(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    cart = await view_cart(session, customer_id)

    preview = await preview_order(session, customer_id)

    assert preview.restaurant_name == "Chaat Hub 1"
    assert [item.model_dump() for item in preview.items] == [
        {"dish_id": DOSA, "name": "Mysore Masala Dosa", "unit_price": 343, "quantity": 2},
        {"dish_id": IDLI, "name": "Idli Sambar", "unit_price": 286, "quantity": 1},
    ]
    assert (preview.total, preview.eta_minutes) == (972, 51) == (cart.total, cart.eta_minutes)
    assert preview.address == "City centre, Bengaluru"
    assert await view_cart(session, customer_id) == cart  # the Cart is unchanged

    saved = await session.get_one(OrderPreview, preview.confirmation_id)
    await session.refresh(saved)  # read the row back from Postgres
    _, address = await get_profile(session, customer_id)
    assert (saved.customer_id, saved.restaurant_id) == (customer_id, "R001")
    assert saved.address_id == address.id
    assert saved.items == [item.model_dump() for item in preview.items]
    assert (saved.total, saved.eta_minutes) == (972, 51)
    assert saved.expires_at == preview.expires_at == saved.created_at + timedelta(minutes=10)
    assert saved.used_at is None


async def test_an_empty_cart_has_no_preview(session: AsyncSession) -> None:
    with pytest.raises(RefusedError) as refusal:
        await preview_order(session, await add_customer(session))

    assert refusal.value.reason_code == "EMPTY_CART"
    assert await count(session, OrderPreview) == 0


async def test_a_dish_blocked_after_it_was_added_stops_the_preview(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    await set_cart_item(session, customer_id, LEMON_RICE, 1)
    await update_profile(session, customer_id, {"allergens": ["peanut"]})
    before = await view_cart(session, customer_id)

    with pytest.raises(RefusedError) as refusal:
        await preview_order(session, customer_id)

    assert refusal.value.reason_code == "ALLERGEN_BLOCKED"
    assert "Lemon Rice" in refusal.value.message
    assert await count(session, OrderPreview) == 0
    assert await view_cart(session, customer_id) == before


@pytest.mark.parametrize(
    ("budget", "codes"), [(971, ["OVER_BUDGET"]), (972, []), (None, []), (0, ["OVER_BUDGET"])]
)
async def test_only_a_total_above_the_budget_gives_a_warning(
    session: AsyncSession, seed_restaurants, budget: int | None, codes: list[str]
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session, budget=budget)

    preview = await preview_order(session, customer_id)

    assert [warning.code for warning in preview.warnings] == codes


@pytest.mark.parametrize(("price", "needed"), [(2000, False), (2001, True)])
async def test_only_a_total_above_2000_needs_the_high_value_acknowledgement(
    session: AsyncSession, seed_restaurants, price: int, needed: bool
) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session)
    await set_price(session, DOSA, price)
    await set_cart_item(session, customer_id, DOSA, 1)

    preview = await preview_order(session, customer_id)

    assert preview.total == price
    assert preview.needs_high_value_acknowledgement is needed
