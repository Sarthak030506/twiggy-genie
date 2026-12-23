from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import insert, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.models import Address, Cart, CartItem, Customer, Dish, Order, OrderItem, OrderPreview
from tests.test_catalogue_models import make_dish, make_restaurant
from tests.test_customer_models import add_customer_with_address

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
ITEMS = [{"dish_id": "D0001", "name": "Mysore Masala Dosa", "unit_price": 343, "quantity": 2}]


@pytest.fixture
async def customer_and_address(session: AsyncSession) -> tuple[Customer, Address]:
    """A Customer with an Address and an empty Cart, plus Restaurant R001 selling D0001."""
    session.add(make_restaurant())
    customer, address = await add_customer_with_address(session)
    session.add_all([make_dish(), Cart(customer_id=customer.id)])
    await session.flush()
    return customer, address


async def add_preview(session: AsyncSession, customer: Customer, address: Address) -> OrderPreview:
    preview = OrderPreview(
        customer_id=customer.id,
        restaurant_id="R001",
        address_id=address.id,
        items=ITEMS,
        total=686,
        eta_minutes=25,
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=10),
    )
    session.add(preview)
    await session.flush()
    return preview


def make_order(preview: OrderPreview) -> Order:
    return Order(
        customer_id=preview.customer_id,
        order_preview_id=preview.id,
        restaurant_id=preview.restaurant_id,
        address_id=preview.address_id,
        total=preview.total,
        eta_minutes=preview.eta_minutes,
        placed_at=NOW,
    )


# The two tests below use insert() because the session itself objects to a repeated key.
# insert() sends the row to Postgres, which is what is being tested.


async def test_second_cart_for_a_customer_is_refused(
    session: AsyncSession, customer_and_address
) -> None:
    customer, _ = customer_and_address

    with pytest.raises(IntegrityError, match="pk_carts"):
        await session.execute(insert(Cart).values(customer_id=customer.id))


async def test_repeated_dish_in_a_cart_is_refused(
    session: AsyncSession, customer_and_address
) -> None:
    customer, _ = customer_and_address
    row = {"customer_id": customer.id, "dish_id": "D0001", "quantity": 1}
    await session.execute(insert(CartItem).values(row))

    with pytest.raises(IntegrityError, match="pk_cart_items"):
        await session.execute(insert(CartItem).values(row))


async def test_cart_item_quantity_zero_is_refused(
    session: AsyncSession, customer_and_address
) -> None:
    customer, _ = customer_and_address
    session.add(CartItem(customer_id=customer.id, dish_id="D0001", quantity=0))

    with pytest.raises(IntegrityError, match="ck_cart_items_quantity"):
        await session.flush()


async def test_order_preview_returns_frozen_items_and_expiry(
    session: AsyncSession, customer_and_address
) -> None:
    preview = await add_preview(session, *customer_and_address)
    await session.refresh(preview)  # read the row back from Postgres

    assert preview.items == ITEMS
    assert preview.expires_at.tzinfo is not None
    assert preview.expires_at == NOW + timedelta(minutes=10)
    assert preview.used_at is None


async def test_second_order_from_one_preview_is_refused(
    session: AsyncSession, customer_and_address
) -> None:
    preview = await add_preview(session, *customer_and_address)
    session.add(make_order(preview))
    await session.flush()
    session.add(make_order(preview))

    with pytest.raises(IntegrityError, match="uq_orders_order_preview_id"):
        await session.flush()


async def test_order_item_keeps_its_price_after_the_dish_changes(
    session: AsyncSession, customer_and_address
) -> None:
    order = make_order(await add_preview(session, *customer_and_address))
    session.add(order)
    await session.flush()
    dish = await session.get_one(Dish, "D0001")
    item = OrderItem(
        order_id=order.id, dish_id=dish.id, name=dish.name, unit_price=dish.price, quantity=2
    )
    session.add(item)
    await session.flush()

    dish.price = 999
    await session.flush()
    await session.refresh(dish)
    await session.refresh(item)

    assert dish.price == 999
    assert item.unit_price == 343


@pytest.mark.parametrize("table", ["addresses", "carts", "order_previews", "orders"])
async def test_table_requires_a_customer(engine: AsyncEngine, table: str) -> None:
    async with engine.connect() as connection:
        # The inspector is synchronous, so it runs inside run_sync.
        column_list = await connection.run_sync(lambda sync: inspect(sync).get_columns(table))
        key_list = await connection.run_sync(lambda sync: inspect(sync).get_foreign_keys(table))
    columns = {column["name"]: column for column in column_list}
    points_to = {key["constrained_columns"][0]: key["referred_table"] for key in key_list}

    assert columns["customer_id"]["nullable"] is False
    assert points_to["customer_id"] == "customers"
