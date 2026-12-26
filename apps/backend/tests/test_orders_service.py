import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.settings import get_settings
from app.models import (
    Address,
    BearerToken,
    Cart,
    CartItem,
    Customer,
    Dish,
    Order,
    OrderItem,
    OrderPreview,
    Profile,
    Restaurant,
)
from app.services.cart import CartView, set_cart_item, view_cart
from app.services.guardrails import RefusedError
from app.services.orders import (
    OrderView,
    UnknownOrderError,
    cancel_order,
    find_order_updates,
    follow_order,
    get_order,
    place_order,
    preview_order,
    track_orders,
)
from app.services.profile import get_profile, update_profile
from tests.test_cart_service import CHICKEN, CUSTARD, DOSA, EMPTY, IDLI, LEMON_RICE
from tests.test_catalogue_models import make_dish, make_restaurant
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


async def test_an_address_changed_during_the_preview_does_not_mix_with_the_old_eta(
    session: AsyncSession, seed_restaurants, monkeypatch: pytest.MonkeyPatch
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    _, old_address = await get_profile(session, customer_id)

    async def view_cart_then_move(session: AsyncSession, customer_id: uuid.UUID) -> CartView:
        cart = await view_cart(session, customer_id)
        address = {"city": "Bengaluru", "area": "Indiranagar", "street": "Flat 4, 12th Main"}
        await update_profile(session, customer_id, {"address": address})
        return cart

    with monkeypatch.context() as patch:  # only for this one call
        patch.setattr("app.services.orders.view_cart", view_cart_then_move)
        preview = await preview_order(session, customer_id)

    # Both belong to the old Address: 51 minutes is the ETA for the centre of Bengaluru.
    assert (preview.address, preview.eta_minutes) == ("City centre, Bengaluru", 51)
    saved = await session.get_one(OrderPreview, preview.confirmation_id)
    assert saved.address_id == old_address.id
    # So the Customer has to preview again, and then sees the new Address with its own ETA.
    refusal = await refused(session, customer_id, str(preview.confirmation_id))
    assert refusal.reason_code == "ADDRESS_CHANGED"
    assert (await preview_order(session, customer_id)).eta_minutes == 49


# Placing the Order


async def get_confirmation_id(session: AsyncSession, customer_id: uuid.UUID) -> str:
    return str((await preview_order(session, customer_id)).confirmation_id)


async def expire(session: AsyncSession, confirmation_id: str) -> None:
    preview = await session.get_one(OrderPreview, uuid.UUID(confirmation_id))
    preview.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await session.commit()


async def used_times(session: AsyncSession) -> list[datetime | None]:
    return list(await session.scalars(select(OrderPreview.used_at).order_by(OrderPreview.id)))


async def refused(session: AsyncSession, customer_id: uuid.UUID, *args) -> RefusedError:
    """Calls place_order(), which must refuse and change nothing. Returns the refusal."""
    cart = await view_cart(session, customer_id)
    orders = await count(session, Order)
    used = await used_times(session)

    with pytest.raises(RefusedError) as refusal:
        await place_order(session, customer_id, *args)
    await session.commit()  # even a later commit has nothing to save

    assert await view_cart(session, customer_id) == cart
    assert await count(session, Order) == orders
    assert await used_times(session) == used
    return refusal.value


async def test_the_order_matches_the_preview_and_empties_the_cart(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")
    customer_id = await fill_cart(session)
    preview = await preview_order(session, customer_id)

    order = await place_order(session, customer_id, str(preview.confirmation_id))

    assert order.status == "PLACED"
    assert order.items == preview.items
    assert (order.total, order.eta_minutes) == (preview.total, preview.eta_minutes)
    assert (order.restaurant_name, order.address) == (preview.restaurant_name, preview.address)
    assert order.cancelled_at is None
    saved = await session.get_one(Order, order.order_id)
    assert (saved.customer_id, saved.order_preview_id) == (customer_id, preview.confirmation_id)
    assert await used_times(session) == [order.placed_at]
    assert await view_cart(session, customer_id) == EMPTY
    # The Cart no longer belongs to R001, so a Dish from R007 is accepted.
    assert (await set_cart_item(session, customer_id, CUSTARD, 1)).restaurant_id == "R007"


@pytest.mark.parametrize("confirmation_id", ["fake", "", "\x00", str(uuid.uuid4())])
async def test_an_unknown_confirmation_id_is_refused(
    session: AsyncSession, seed_restaurants, confirmation_id: str
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)

    refusal = await refused(session, customer_id, confirmation_id)

    assert refusal.reason_code == "CONFIRMATION_INVALID"


async def test_another_customers_confirmation_id_is_refused(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    asha = await fill_cart(session)
    ravi = await fill_cart(session)  # the same Dishes, so only the Customer differs
    ashas_id = await get_confirmation_id(session, asha)

    refusal = await refused(session, ravi, ashas_id)

    assert refusal.reason_code == "CONFIRMATION_INVALID"
    assert (await place_order(session, asha, ashas_id)).total == 972  # it still works for Asha


async def test_a_second_use_is_refused_with_the_first_orders_id(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    confirmation_id = await get_confirmation_id(session, customer_id)
    order = await place_order(session, customer_id, confirmation_id)

    refusal = await refused(session, customer_id, confirmation_id)
    assert (refusal.reason_code, refusal.order_id) == ("CONFIRMATION_USED", order.order_id)

    # The same answer after the 10 minutes, and with the same Dishes in the Cart again.
    await expire(session, confirmation_id)
    await set_cart_item(session, customer_id, DOSA, 2)
    await set_cart_item(session, customer_id, IDLI, 1)
    refusal = await refused(session, customer_id, confirmation_id)
    assert (refusal.reason_code, refusal.order_id) == ("CONFIRMATION_USED", order.order_id)


async def test_an_expired_confirmation_id_is_refused(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    confirmation_id = await get_confirmation_id(session, customer_id)
    await expire(session, confirmation_id)

    refusal = await refused(session, customer_id, confirmation_id)

    assert refusal.reason_code == "CONFIRMATION_EXPIRED"


@pytest.mark.parametrize(
    ("dish_id", "quantity"),
    [(DOSA, 3), (CHICKEN, 1), (IDLI, 0)],
    ids=["quantity changed", "Dish added", "Dish removed"],
)
async def test_a_changed_cart_is_refused(
    session: AsyncSession, seed_restaurants, dish_id: str, quantity: int
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    confirmation_id = await get_confirmation_id(session, customer_id)
    await set_cart_item(session, customer_id, dish_id, quantity)

    refusal = await refused(session, customer_id, confirmation_id)

    assert refusal.reason_code == "CART_CHANGED"


async def test_a_changed_price_is_refused(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    confirmation_id = await get_confirmation_id(session, customer_id)
    await set_price(session, DOSA, 344)

    refusal = await refused(session, customer_id, confirmation_id)

    assert refusal.reason_code == "CART_CHANGED"


async def test_a_cart_changed_and_changed_back_still_works(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    older_id = await get_confirmation_id(session, customer_id)
    await get_confirmation_id(session, customer_id)  # a newer preview does not cancel the older one
    await set_cart_item(session, customer_id, DOSA, 3)
    await set_cart_item(session, customer_id, DOSA, 2)

    assert (await place_order(session, customer_id, older_id)).total == 972


async def test_a_new_address_in_the_same_city_is_refused(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    confirmation_id = await get_confirmation_id(session, customer_id)
    address = {"city": "Bengaluru", "area": "Indiranagar", "street": "Flat 4, 12th Main"}
    await update_profile(session, customer_id, {"address": address})

    refusal = await refused(session, customer_id, confirmation_id)

    assert refusal.reason_code == "ADDRESS_CHANGED"


@pytest.mark.parametrize(
    ("dish_id", "changes", "reason_code"),
    [
        (LEMON_RICE, {"allergens": ["peanut"]}, "ALLERGEN_BLOCKED"),
        (CHICKEN, {"diet": "veg"}, "DIET_BLOCKED"),
    ],
)
async def test_a_profile_changed_after_the_preview_stops_the_order(
    session: AsyncSession, seed_restaurants, dish_id: str, changes: dict, reason_code: str
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    await set_cart_item(session, customer_id, dish_id, 1)
    confirmation_id = await get_confirmation_id(session, customer_id)
    await update_profile(session, customer_id, changes)

    refusal = await refused(session, customer_id, confirmation_id)

    assert refusal.reason_code == reason_code


async def test_a_restaurant_closed_after_the_preview_stops_the_order(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    confirmation_id = await get_confirmation_id(session, customer_id)
    (await session.get_one(Restaurant, "R001")).is_open = False
    await session.commit()

    refusal = await refused(session, customer_id, confirmation_id)

    assert refusal.reason_code == "RESTAURANT_CLOSED"


async def test_a_slower_dish_does_not_refuse_the_order(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    confirmation_id = await get_confirmation_id(session, customer_id)
    (await session.get_one(Dish, IDLI)).prep_minutes = 45
    await session.commit()
    assert (await view_cart(session, customer_id)).eta_minutes == 66

    assert (await place_order(session, customer_id, confirmation_id)).eta_minutes == 51


async def preview_total(session: AsyncSession, total: int) -> tuple[uuid.UUID, str]:
    """A Customer and their Confirmation ID, for one Dosa at this price. Needs R001."""
    customer_id = await add_customer(session)
    await set_price(session, DOSA, total)
    await set_cart_item(session, customer_id, DOSA, 1)
    return customer_id, await get_confirmation_id(session, customer_id)


async def test_an_order_of_exactly_2000_needs_no_acknowledgement(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, confirmation_id = await preview_total(session, 2000)

    assert (await place_order(session, customer_id, confirmation_id)).total == 2000


async def test_an_order_above_2000_is_refused_until_it_is_acknowledged(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, confirmation_id = await preview_total(session, 2001)

    refusal = await refused(session, customer_id, confirmation_id)
    assert refusal.reason_code == "HIGH_VALUE_NOT_ACKNOWLEDGED"

    order = await place_order(session, customer_id, confirmation_id, acknowledge_high_value=True)
    assert order.total == 2001


async def test_the_acknowledgement_does_nothing_for_a_small_order(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id = await fill_cart(session)
    confirmation_id = await get_confirmation_id(session, customer_id)

    order = await place_order(session, customer_id, confirmation_id, acknowledge_high_value=True)

    assert order.total == 972


async def test_the_acknowledgement_is_asked_for_last(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, confirmation_id = await preview_total(session, 2001)
    await expire(session, confirmation_id)

    # With the flag or without it, the answer is the same.
    for acknowledged in (False, True):
        refusal = await refused(session, customer_id, confirmation_id, acknowledged)
        assert refusal.reason_code == "CONFIRMATION_EXPIRED"


# Reading and cancelling the Order


async def add_order(session: AsyncSession, percent: int = 0) -> tuple[uuid.UUID, str]:
    """A Customer and the id of their Order, with this much of its ETA gone. Needs R001."""
    customer_id = await fill_cart(session)
    return customer_id, await order_cart(session, customer_id, percent)


async def order_cart(session: AsyncSession, customer_id: uuid.UUID, percent: int) -> str:
    """Orders what is in the Cart. Returns the Order's id, with this much of its ETA gone."""
    confirmation_id = await get_confirmation_id(session, customer_id)
    order_id = (await place_order(session, customer_id, confirmation_id)).order_id
    await move_order(session, str(order_id), percent)
    return str(order_id)


async def move_order(session: AsyncSession, order_id: str, percent: int) -> None:
    """Moves placed_at back, so that this much of the ETA is gone now."""
    order = await session.get_one(Order, uuid.UUID(order_id))
    eta = timedelta(minutes=order.eta_minutes) / get_settings().simulator_speed
    order.placed_at = datetime.now(UTC) - eta * percent / 100
    await session.commit()


async def order_again(session: AsyncSession, customer_id: uuid.UUID, percent: int) -> str:
    """One more Order for this Customer: a single Dosa. Needs R001."""
    await set_cart_item(session, customer_id, DOSA, 1)
    return await order_cart(session, customer_id, percent)


@pytest.mark.parametrize(
    ("percent", "status"),
    [
        (0, "PLACED"),
        (10, "ACCEPTED"),
        (30, "PREPARING"),
        (60, "OUT_FOR_DELIVERY"),
        (100, "DELIVERED"),
    ],
)
async def test_reading_an_order_gives_its_current_status(
    session: AsyncSession, seed_restaurants, percent: int, status: str
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id = await add_order(session, percent)

    order = await get_order(session, customer_id, order_id)

    assert (str(order.order_id), order.status) == (order_id, status)
    assert [(item.dish_id, item.quantity) for item in order.items] == [(DOSA, 2), (IDLI, 1)]
    assert (order.restaurant_name, order.address) == ("Chaat Hub 1", "City centre, Bengaluru")
    assert (order.total, order.eta_minutes, order.cancelled_at) == (972, 51, None)


async def test_a_later_price_does_not_change_a_past_order(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id = await add_order(session)
    before = await get_order(session, customer_id, order_id)

    await set_price(session, DOSA, 999)

    assert await get_order(session, customer_id, order_id) == before


@pytest.mark.parametrize("percent", [0, 10])
async def test_an_order_can_be_cancelled_before_cooking_starts(
    session: AsyncSession, seed_restaurants, percent: int
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id = await add_order(session, percent)

    cancelled = await cancel_order(session, customer_id, order_id)

    assert cancelled.status == "CANCELLED"
    assert cancelled.cancelled_at is not None
    assert await get_order(session, customer_id, order_id) == cancelled
    assert await view_cart(session, customer_id) == EMPTY  # the Cart is not filled again
    assert await cancel_order(session, customer_id, order_id) == cancelled  # same cancelled_at


@pytest.mark.parametrize(
    ("percent", "status"), [(30, "PREPARING"), (60, "OUT_FOR_DELIVERY"), (100, "DELIVERED")]
)
async def test_an_order_cannot_be_cancelled_once_cooking_starts(
    session: AsyncSession, seed_restaurants, percent: int, status: str
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id = await add_order(session, percent)
    before = await get_order(session, customer_id, order_id)

    with pytest.raises(RefusedError) as refusal:
        await cancel_order(session, customer_id, order_id)
    await session.commit()

    assert refusal.value.reason_code == "TOO_LATE_TO_CANCEL"
    assert status in refusal.value.message
    assert await get_order(session, customer_id, order_id) == before


@pytest.mark.parametrize("call", [get_order, cancel_order, track_orders])
async def test_an_unknown_order_and_another_customers_look_the_same(
    session: AsyncSession, seed_restaurants, call
) -> None:
    await seed_restaurants("R001")
    asha, ashas_order = await add_order(session)
    ravi = await add_customer(session)

    for order_id in ("fake", "\x00", str(uuid.uuid4()), ashas_order):
        with pytest.raises(UnknownOrderError) as error:
            await call(session, ravi, order_id)
        assert str(error.value) == f"There is no Order {order_id}"
    assert (await get_order(session, asha, ashas_order)).status == "PLACED"


# Following an Order


class Looks:
    """Gives follow_order the test's session, and does the next of `steps` before each look.

    A step is how much of the ETA is gone, in percent, or "cancel".
    """

    def __init__(self, session: AsyncSession, customer_id: uuid.UUID, order_id: str) -> None:
        self.session, self.customer_id, self.order_id = session, customer_id, order_id
        self.steps: list[int | str] = []
        self.is_open = False

    @asynccontextmanager
    async def open_session(self) -> AsyncIterator[AsyncSession]:
        step = self.steps.pop(0)  # fails if follow_order looks more often than expected
        if step == "cancel":
            await cancel_order(self.session, self.customer_id, self.order_id)
        else:
            await move_order(self.session, self.order_id, step)
        self.is_open = True
        yield self.session
        self.is_open = False


@pytest.fixture
async def looks(session: AsyncSession, seed_restaurants, monkeypatch: pytest.MonkeyPatch) -> Looks:
    await seed_restaurants("R001")
    looks = Looks(session, *await add_order(session))
    monkeypatch.setattr("app.services.orders.open_session", looks.open_session)
    monkeypatch.setattr("app.services.orders.CHECK_SECONDS", 0)
    return looks


@pytest.mark.parametrize(
    ("steps", "statuses"),
    [
        (
            [0, 0, 0, 10, 10, 30, 60, 60, 100],  # an unchanged Order Status is not sent again
            ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"],
        ),
        ([0, 60, 100], ["PLACED", "OUT_FOR_DELIVERY", "DELIVERED"]),  # a slow look skips some
        ([10, 10, "cancel"], ["ACCEPTED", "CANCELLED"]),
        ([100], ["DELIVERED"]),
        (["cancel"], ["CANCELLED"]),
    ],
)
async def test_following_an_order_gives_each_new_status_once_and_then_ends(
    looks: Looks, steps: list, statuses: list[str]
) -> None:
    looks.steps = steps

    views = [view async for view in follow_order(looks.customer_id, looks.order_id)]

    assert [view.status for view in views] == statuses
    assert looks.steps == []  # it did not stop early
    assert views[-1] == await get_order(looks.session, looks.customer_id, looks.order_id)


async def test_following_an_order_holds_no_session_while_it_waits(
    looks: Looks, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits = []

    async def sleep(seconds: float) -> None:
        waits.append((seconds, looks.is_open))

    # Only the name in that file is replaced, and not asyncio itself.
    monkeypatch.setattr("app.services.orders.asyncio", SimpleNamespace(sleep=sleep))
    monkeypatch.setattr("app.services.orders.CHECK_SECONDS", 2)
    looks.steps = [0, 0, 100]

    async for _ in follow_order(looks.customer_id, looks.order_id):
        assert not looks.is_open

    assert waits == [(2, False), (2, False)]


async def test_an_order_that_is_not_yours_cannot_be_followed(looks: Looks) -> None:
    ravi = await add_customer(looks.session)

    for order_id in ("fake", str(uuid.uuid4()), looks.order_id):
        looks.steps = [0]
        with pytest.raises(UnknownOrderError):
            await anext(follow_order(ravi, order_id))


# Tracking Orders


async def tracked(session: AsyncSession, customer_id: uuid.UUID, *args) -> list[tuple[str, str]]:
    """The id and the Order Status of each Order that track_orders() returns."""
    orders = await track_orders(session, customer_id, *args)
    return [(str(order.order_id), order.status) for order in orders]


async def test_tracking_with_an_id_gives_only_that_order(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, delivered = await add_order(session, 100)
    cancelled = await order_again(session, customer_id, 0)
    await cancel_order(session, customer_id, cancelled)
    on_the_way = await order_again(session, customer_id, 0)

    assert await tracked(session, customer_id, delivered) == [(delivered, "DELIVERED")]
    assert await tracked(session, customer_id, cancelled) == [(cancelled, "CANCELLED")]
    assert await tracked(session, customer_id, on_the_way) == [(on_the_way, "PLACED")]


async def test_tracking_without_an_id_gives_every_order_on_the_way(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, older = await add_order(session, 60)
    await order_again(session, customer_id, 100)
    newer = await order_again(session, customer_id, 10)
    cancelled = await order_again(session, customer_id, 0)
    await cancel_order(session, customer_id, cancelled)

    assert await tracked(session, customer_id) == [
        (newer, "ACCEPTED"),
        (older, "OUT_FOR_DELIVERY"),
    ]


@pytest.mark.parametrize(
    ("percent", "status"),
    [(0, "PLACED"), (10, "ACCEPTED"), (30, "PREPARING"), (60, "OUT_FOR_DELIVERY")],
)
async def test_each_of_these_statuses_counts_as_on_the_way(
    session: AsyncSession, seed_restaurants, percent: int, status: str
) -> None:
    await seed_restaurants("R001")
    customer_id, order_id = await add_order(session, percent)
    # Newer, so it would be the one returned if the first did not count as on the way.
    cancelled = await order_again(session, customer_id, 0)
    await cancel_order(session, customer_id, cancelled)

    assert await tracked(session, customer_id) == [(order_id, status)]


async def test_with_none_on_the_way_only_the_latest_order_comes_back(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, _ = await add_order(session, 200)

    delivered = await order_again(session, customer_id, 100)
    assert await tracked(session, customer_id) == [(delivered, "DELIVERED")]

    cancelled = await order_again(session, customer_id, 0)
    await cancel_order(session, customer_id, cancelled)
    assert await tracked(session, customer_id) == [(cancelled, "CANCELLED")]


async def test_a_customer_who_never_ordered_has_nothing_to_track(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    await add_order(session)  # another Customer's

    assert await track_orders(session, await add_customer(session)) == []


async def updates(session: AsyncSession, customer_id: uuid.UUID, *order_ids) -> list[tuple]:
    found = await find_order_updates(session, customer_id, list(order_ids))
    return [(str(update.order_id), update.status) for update in found]


async def test_the_updates_of_two_orders_come_in_the_order_they_happened(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    customer_id, first = await add_order(session, 100)
    second = await order_again(session, customer_id, 15)

    assert await updates(session, customer_id, second, first) == [
        (first, "ACCEPTED"),
        (first, "PREPARING"),
        (first, "OUT_FOR_DELIVERY"),
        # The second Order was accepted 5 percent of its ETA ago, and the first arrived just now.
        (second, "ACCEPTED"),
        (first, "DELIVERED"),
    ]
    assert await updates(session, customer_id, second) == [(second, "ACCEPTED")]
    [update] = await find_order_updates(session, customer_id, [second])
    assert update.restaurant_name == "Chaat Hub 1"


async def test_only_your_own_orders_have_updates(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants("R001")
    asha, order_id = await add_order(session, 100)
    ravi = await add_customer(session)

    assert await updates(session, ravi, order_id) == []
    assert await updates(session, asha, "not-an-id", str(uuid.uuid4())) == []
    assert await updates(session, asha) == []


async def test_two_calls_at_once_place_one_order_and_cancel_it_once(engine: AsyncEngine) -> None:
    """Needs two real connections, so its commits are real and it deletes its rows at the end."""
    both_connected = asyncio.Barrier(2)

    async def on_its_own_connection(call, *args):
        async with AsyncSession(engine, expire_on_commit=False) as session:
            # Connecting is slow. Without this wait, one call ends before the other has started.
            await session.connection()
            await both_connected.wait()
            return await call(session, *args)

    async def twice_at_once(call, *args) -> list:
        # return_exceptions gives a refusal back as a result, so both calls can be looked at.
        calls = [on_its_own_connection(call, *args) for _ in range(2)]
        return await asyncio.gather(*calls, return_exceptions=True)

    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            session.add(make_restaurant())
            await session.flush()
            session.add(make_dish())
            customer_id = await add_customer(session)  # this commits all of them
            await set_cart_item(session, customer_id, DOSA, 1)
            confirmation_id = await get_confirmation_id(session, customer_id)

        results = await twice_at_once(place_order, customer_id, confirmation_id)
        [order] = [result for result in results if isinstance(result, OrderView)]
        [refusal] = [result for result in results if isinstance(result, RefusedError)]
        assert refusal.reason_code == "CONFIRMATION_USED"
        assert refusal.order_id == order.order_id
        async with AsyncSession(engine) as session:
            assert await count(session, Order) == 1

        first, second = await twice_at_once(cancel_order, customer_id, str(order.order_id))
        assert first.status == "CANCELLED"
        assert first.cancelled_at == second.cancelled_at
    finally:
        async with AsyncSession(engine) as session:
            # In this order, because each table is pointed to by the ones before it.
            ordering = (OrderItem, Order, OrderPreview, CartItem, Cart)
            others = (Profile, Address, BearerToken, Customer, Dish, Restaurant)
            for table in ordering + others:
                await session.execute(delete(table))
            await session.commit()
