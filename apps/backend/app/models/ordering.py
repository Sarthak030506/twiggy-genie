"""From Cart to Order. The keys here enforce rules: see docs/design/data-models.md, section 2."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Cart(Base):
    __tablename__ = "carts"

    # The Customer is the key, so a Customer cannot have two Carts.
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), primary_key=True)
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))  # blank: empty


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity"),)

    # Together these are the key, so a Dish has one row per Cart.
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("carts.customer_id"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]


class OrderPreview(Base):
    __tablename__ = "order_previews"

    # This id is the Confirmation ID. uuid4 is random, so it cannot be guessed.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"))
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    address_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("addresses.id"))
    # Frozen copy of the Cart, sorted by dish_id: [{dish_id, name, unit_price, quantity}, ...]
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    total: Mapped[int]  # whole rupees
    eta_minutes: Mapped[int]
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class Order(Base):
    """Order Status is not stored: it is worked out from placed_at and cancelled_at."""

    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    # Unique, so one Confirmation ID can never produce two Orders, even if two calls race.
    order_preview_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("order_previews.id"), unique=True
    )
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    address_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("addresses.id"))
    total: Mapped[int]  # whole rupees
    eta_minutes: Mapped[int]
    placed_at: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]


class OrderItem(Base):
    __tablename__ = "order_items"

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    # Copied from the Dish, so a later price change does not rewrite a past Order.
    name: Mapped[str]
    unit_price: Mapped[int]
    quantity: Mapped[int]
