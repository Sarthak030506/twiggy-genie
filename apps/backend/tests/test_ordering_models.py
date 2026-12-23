from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, insert, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Address, Cart, CartItem, Customer, Dish, Order, OrderItem, OrderPreview
from tests.test_catalogue_models import make_dish, make_restaurant
from tests.test_customer_models import add_customer_with_address

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
ITEMS = [{"dish_id": "D0001", "name": "Mysore Masala Dosa", "unit_price": 343, "quantity": 2}]


@pytest.fixture
def customer_and_address(session: Session) -> tuple[Customer, Address]:
    """A Customer with an Address and an empty Cart, plus Restaurant R001 selling D0001."""
    session.add(make_restaurant())
    customer, address = add_customer_with_address(session)
    session.add_all([make_dish(), Cart(customer_id=customer.id)])
    session.flush()
    return customer, address


def add_preview(session: Session, customer: Customer, address: Address) -> OrderPreview:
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
    session.flush()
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


def test_second_cart_for_a_customer_is_refused(session: Session, customer_and_address) -> None:
    customer, _ = customer_and_address

    with pytest.raises(IntegrityError, match="pk_carts"):
        session.execute(insert(Cart).values(customer_id=customer.id))


def test_repeated_dish_in_a_cart_is_refused(session: Session, customer_and_address) -> None:
    customer, _ = customer_and_address
    row = {"customer_id": customer.id, "dish_id": "D0001", "quantity": 1}
    session.execute(insert(CartItem).values(row))

    with pytest.raises(IntegrityError, match="pk_cart_items"):
        session.execute(insert(CartItem).values(row))


def test_cart_item_quantity_zero_is_refused(session: Session, customer_and_address) -> None:
    customer, _ = customer_and_address
    session.add(CartItem(customer_id=customer.id, dish_id="D0001", quantity=0))

    with pytest.raises(IntegrityError, match="ck_cart_items_quantity"):
        session.flush()


def test_order_preview_returns_frozen_items_and_expiry(
    session: Session, customer_and_address
) -> None:
    preview = add_preview(session, *customer_and_address)
    session.expire_all()  # forget the objects in memory, so the next read comes from Postgres

    assert preview.items == ITEMS
    assert preview.expires_at.tzinfo is not None
    assert preview.expires_at == NOW + timedelta(minutes=10)
    assert preview.used_at is None


def test_second_order_from_one_preview_is_refused(session: Session, customer_and_address) -> None:
    preview = add_preview(session, *customer_and_address)
    session.add(make_order(preview))
    session.flush()
    session.add(make_order(preview))

    with pytest.raises(IntegrityError, match="uq_orders_order_preview_id"):
        session.flush()


def test_order_item_keeps_its_price_after_the_dish_changes(
    session: Session, customer_and_address
) -> None:
    order = make_order(add_preview(session, *customer_and_address))
    session.add(order)
    session.flush()
    dish = session.get_one(Dish, "D0001")
    session.add(
        OrderItem(
            order_id=order.id, dish_id=dish.id, name=dish.name, unit_price=dish.price, quantity=2
        )
    )
    session.flush()

    dish.price = 999
    session.flush()
    session.expire_all()

    assert session.get_one(Dish, "D0001").price == 999
    assert session.get_one(OrderItem, (order.id, "D0001")).unit_price == 343


@pytest.mark.parametrize("table", ["addresses", "carts", "order_previews", "orders"])
def test_table_requires_a_customer(engine: Engine, table: str) -> None:
    database = inspect(engine)
    columns = {column["name"]: column for column in database.get_columns(table)}
    points_to = {
        key["constrained_columns"][0]: key["referred_table"]
        for key in database.get_foreign_keys(table)
    }

    assert columns["customer_id"]["nullable"] is False
    assert points_to["customer_id"] == "customers"
