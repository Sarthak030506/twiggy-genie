import asyncio
import uuid

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.models import (
    Address,
    BearerToken,
    Cart,
    CartItem,
    Customer,
    Dish,
    Profile,
    Restaurant,
)
from app.services.cart import CartView, UnknownDishError, set_cart_item, view_cart
from app.services.guardrails import RefusedError
from app.services.profile import update_profile
from tests.test_catalogue_models import make_dish, make_restaurant
from tests.test_catalogue_service import add_customer

EMPTY = CartView(restaurant_id=None, restaurant_name=None, items=[], total=0, eta_minutes=None)

# From R001, Chaat Hub 1, which is 21 minutes from the centre of Bengaluru.
DOSA = "D0001"  # veg, not jain, no Allergens, Rs 343, 10 minutes to cook
CHICKEN = "D0002"  # nonveg, Rs 286, 18 minutes
UPMA = "D0003"  # veg, gluten and tree_nut
IDLI = "D0005"  # Rs 286, 30 minutes
LEMON_RICE = "D0010"  # veg, peanut
CUSTARD = "D0153"  # from R007, Dosa Junction 7
DABELI = "D0301"  # from R013, which is closed


def quantities(cart: CartView) -> dict[str, int]:
    return {item.dish_id: item.quantity for item in cart.items}


def reason_codes(cart: CartView) -> dict[str, str | None]:
    return {item.dish_id: item.reason_code for item in cart.items}


async def test_total_and_eta(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session)

    await set_cart_item(session, customer_id, DOSA, 2)
    cart = await set_cart_item(session, customer_id, IDLI, 1)

    assert (cart.restaurant_id, cart.restaurant_name) == ("R001", "Chaat Hub 1")
    assert [(item.name, item.unit_price, item.quantity) for item in cart.items] == [
        ("Mysore Masala Dosa", 343, 2),
        ("Idli Sambar", 286, 1),
    ]
    assert cart.total == 2 * 343 + 286
    assert cart.eta_minutes == 30 + 21  # the slowest Dish, plus the ride
    assert await view_cart(session, customer_id) == cart


async def test_a_customer_who_never_added_a_dish_has_an_empty_cart(session: AsyncSession) -> None:
    assert await view_cart(session, await add_customer(session)) == EMPTY


async def test_quantity_is_the_final_number(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session)

    await set_cart_item(session, customer_id, DOSA, 2)
    assert quantities(await set_cart_item(session, customer_id, DOSA, 2)) == {DOSA: 2}
    assert quantities(await set_cart_item(session, customer_id, DOSA, 1)) == {DOSA: 1}
    assert await set_cart_item(session, customer_id, DOSA, 0) == EMPTY


async def test_zero_for_a_dish_not_in_the_cart_changes_nothing(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")
    customer_id = await add_customer(session)
    assert await set_cart_item(session, customer_id, IDLI, 0) == EMPTY
    before = await set_cart_item(session, customer_id, DOSA, 2)

    assert await set_cart_item(session, customer_id, IDLI, 0) == before
    assert await set_cart_item(session, customer_id, CUSTARD, 0) == before


async def test_an_emptied_cart_accepts_another_restaurant(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")
    customer_id = await add_customer(session)
    await set_cart_item(session, customer_id, DOSA, 1)
    await set_cart_item(session, customer_id, DOSA, 0)

    cart = await set_cart_item(session, customer_id, CUSTARD, 1)

    assert cart.restaurant_id == "R007"
    assert quantities(cart) == {CUSTARD: 1}


async def test_a_dish_from_another_restaurant_is_refused(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")
    customer_id = await add_customer(session)
    before = await set_cart_item(session, customer_id, DOSA, 2)

    with pytest.raises(RefusedError) as refusal:
        await set_cart_item(session, customer_id, CUSTARD, 1)
    await session.commit()  # even a later commit has nothing to save

    assert refusal.value.reason_code == "DIFFERENT_RESTAURANT"
    assert await view_cart(session, customer_id) == before


@pytest.mark.parametrize(
    ("profile", "allowed", "blocked", "reason_code"),
    [
        ({"allergens": ["peanut"]}, UPMA, LEMON_RICE, "ALLERGEN_BLOCKED"),
        ({"diet": "veg"}, DOSA, CHICKEN, "DIET_BLOCKED"),
        ({"diet": "eggetarian"}, DOSA, CHICKEN, "DIET_BLOCKED"),
        ({"diet": "jain"}, IDLI, DOSA, "DIET_BLOCKED"),
        ({}, CHICKEN, DABELI, "RESTAURANT_CLOSED"),
    ],
)
async def test_a_blocked_dish_is_refused_and_an_allowed_one_is_not(
    session: AsyncSession,
    seed_restaurants,
    profile: dict,
    allowed: str,
    blocked: str,
    reason_code: str,
) -> None:
    await seed_restaurants("R001", "R013")
    customer_id = await add_customer(session, **profile)
    before = await set_cart_item(session, customer_id, allowed, 1)
    assert quantities(before) == {allowed: 1}

    with pytest.raises(RefusedError) as refusal:
        await set_cart_item(session, customer_id, blocked, 1)
    await session.commit()

    assert refusal.value.reason_code == reason_code
    assert await view_cart(session, customer_id) == before


async def test_a_restaurant_in_another_city_is_refused(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session, city="Mumbai")

    with pytest.raises(RefusedError) as refusal:
        await set_cart_item(session, customer_id, DOSA, 1)
    await session.commit()

    assert refusal.value.reason_code == "OUTSIDE_CITY"
    assert await view_cart(session, customer_id) == EMPTY


async def test_a_new_allergen_marks_the_dish_until_it_is_removed(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session)
    await set_cart_item(session, customer_id, DOSA, 1)
    await set_cart_item(session, customer_id, LEMON_RICE, 1)

    await update_profile(session, customer_id, {"allergens": ["peanut"]})

    assert reason_codes(await view_cart(session, customer_id)) == {
        DOSA: None,
        LEMON_RICE: "ALLERGEN_BLOCKED",
    }
    assert reason_codes(await set_cart_item(session, customer_id, LEMON_RICE, 0)) == {DOSA: None}


async def test_a_restaurant_that_closes_marks_the_dish_until_it_is_removed(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session)
    await set_cart_item(session, customer_id, DOSA, 1)

    (await session.get_one(Restaurant, "R001")).is_open = False
    await session.commit()

    assert reason_codes(await view_cart(session, customer_id)) == {DOSA: "RESTAURANT_CLOSED"}
    assert await set_cart_item(session, customer_id, DOSA, 0) == EMPTY


async def test_moving_city_marks_the_dish_until_it_is_removed(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session)
    await set_cart_item(session, customer_id, DOSA, 1)

    address = {"city": "Mumbai", "area": "Powai", "street": "Flat 9, Lake Road"}
    await update_profile(session, customer_id, {"address": address})

    assert reason_codes(await view_cart(session, customer_id)) == {DOSA: "OUTSIDE_CITY"}
    assert await set_cart_item(session, customer_id, DOSA, 0) == EMPTY


async def test_two_customers_carts_never_mix(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants("R001", "R007")
    asha: uuid.UUID = await add_customer(session)
    ravi: uuid.UUID = await add_customer(session)

    await set_cart_item(session, asha, DOSA, 2)
    ravis_cart = await set_cart_item(session, ravi, CUSTARD, 1)
    await set_cart_item(session, ravi, DOSA, 0)  # in Asha's Cart, not in Ravi's

    assert quantities(await view_cart(session, asha)) == {DOSA: 2}
    assert await view_cart(session, ravi) == ravis_cart
    assert quantities(ravis_cart) == {CUSTARD: 1}


async def test_an_unknown_dish_is_refused(session: AsyncSession) -> None:
    with pytest.raises(UnknownDishError):
        await set_cart_item(session, await add_customer(session), "D9999", 1)


async def test_fifty_is_the_most_of_one_dish(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session)

    for quantity in (-1, 51):
        with pytest.raises(ValueError):
            await set_cart_item(session, customer_id, DOSA, quantity)

    assert quantities(await set_cart_item(session, customer_id, DOSA, 50)) == {DOSA: 50}


async def test_replace_cart_leaves_only_the_new_dish(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")
    customer_id = await add_customer(session)
    await set_cart_item(session, customer_id, DOSA, 2)
    await set_cart_item(session, customer_id, IDLI, 1)

    cart = await set_cart_item(session, customer_id, CUSTARD, 3, replace_cart=True)

    assert cart.restaurant_id == "R007"
    assert quantities(cart) == {CUSTARD: 3}
    # The Cart now belongs to R007, so R001 is the other Restaurant.
    with pytest.raises(RefusedError):
        await set_cart_item(session, customer_id, DOSA, 1)


async def test_a_blocked_dish_with_replace_cart_leaves_the_old_cart_whole(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R013")
    customer_id = await add_customer(session)
    before = await set_cart_item(session, customer_id, DOSA, 2)

    with pytest.raises(RefusedError) as refusal:
        await set_cart_item(session, customer_id, DABELI, 1, replace_cart=True)
    await session.commit()

    assert refusal.value.reason_code == "RESTAURANT_CLOSED"
    assert await view_cart(session, customer_id) == before


async def test_replace_cart_does_nothing_for_the_same_restaurant(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await add_customer(session)
    await set_cart_item(session, customer_id, DOSA, 2)

    cart = await set_cart_item(session, customer_id, IDLI, 1, replace_cart=True)

    assert quantities(cart) == {DOSA: 2, IDLI: 1}


async def test_zero_with_replace_cart_never_empties_the_cart(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")
    customer_id = await add_customer(session)
    before = await set_cart_item(session, customer_id, DOSA, 2)

    assert await set_cart_item(session, customer_id, CUSTARD, 0, replace_cart=True) == before


# Without a Cart row, the insert in lock_cart makes the second call wait. With one, only the lock
# does. A Cart row stays after its last Dish is removed, so both really happen.
@pytest.mark.parametrize("has_cart_row", [False, True])
async def test_two_calls_at_once_cannot_mix_two_restaurants(
    engine: AsyncEngine, has_cart_row: bool
) -> None:
    """Needs two real connections, so its commits are real and it deletes its rows at the end."""

    async def add_on_its_own_connection(customer_id: uuid.UUID, dish_id: str) -> CartView:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            return await set_cart_item(session, customer_id, dish_id, 1)

    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            session.add_all([make_restaurant(), make_restaurant(id="R007")])
            await session.flush()
            session.add_all([make_dish(), make_dish(id="D0153", restaurant_id="R007")])
            customer_id = await add_customer(session)  # this commits all of them
            if has_cart_row:
                session.add(Cart(customer_id=customer_id))
                await session.commit()

        # return_exceptions gives the refusal back as a result, so both calls can be looked at.
        results = await asyncio.gather(
            add_on_its_own_connection(customer_id, DOSA),
            add_on_its_own_connection(customer_id, CUSTARD),
            return_exceptions=True,
        )

        [cart] = [result for result in results if isinstance(result, CartView)]
        [refusal] = [result for result in results if isinstance(result, RefusedError)]
        assert refusal.reason_code == "DIFFERENT_RESTAURANT"
        assert len(cart.items) == 1
        async with AsyncSession(engine) as session:
            assert await view_cart(session, customer_id) == cart
    finally:
        async with AsyncSession(engine) as session:
            # In this order, because each table is pointed to by the ones before it.
            tables = (CartItem, Cart, Profile, Address, BearerToken, Customer, Dish, Restaurant)
            for table in tables:
                await session.execute(delete(table))
            await session.commit()
