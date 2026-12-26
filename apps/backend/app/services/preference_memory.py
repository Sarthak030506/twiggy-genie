"""Preference Memory: the Customer's Usual, worked out from their past Orders."""

import uuid

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dish, Order, OrderItem, Restaurant
from app.services.guardrails import find_block
from app.services.profile import get_profile


class UsualView(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_name: str
    price: int  # whole rupees, today's price
    quantity: int  # from the latest Order that had this Dish
    order_count: int  # how many Orders had it
    reason_code: str | None  # set if the Customer cannot order it now


async def find_usual(session: AsyncSession, customer_id: uuid.UUID) -> UsualView | None:
    """The Dish found in the most Orders. None if there are no Orders, or only cancelled ones.

    See docs/design/preference-memory.md.
    """
    not_cancelled = (Order.customer_id == customer_id, Order.cancelled_at.is_(None))
    # An Order has at most one row for a Dish, so counting rows counts Orders and not quantities.
    order_count = func.count()
    most_ordered = (
        select(OrderItem.dish_id, order_count)
        .join(Order, OrderItem.order_id == Order.id)
        .where(*not_cancelled)
        .group_by(OrderItem.dish_id)
        # The latest Order decides a tie. The id is for two Dishes that share that Order.
        .order_by(order_count.desc(), func.max(Order.placed_at).desc(), OrderItem.dish_id)
        .limit(1)
    )
    row = (await session.execute(most_ordered)).first()
    if row is None:
        return None
    dish_id, times = row

    latest_quantity = (
        select(OrderItem.quantity)
        .join(Order, OrderItem.order_id == Order.id)
        .where(*not_cancelled, OrderItem.dish_id == dish_id)
        .order_by(Order.placed_at.desc())
        .limit(1)
    )
    quantity = await session.scalar(latest_quantity)

    dish = await session.get_one(Dish, dish_id)
    restaurant = await session.get_one(Restaurant, dish.restaurant_id)
    profile, address = await get_profile(session, customer_id)
    return UsualView(
        dish_id=dish.id,
        dish_name=dish.name,
        restaurant_name=restaurant.name,
        price=dish.price,
        quantity=quantity,
        order_count=times,
        # Only so that Genie does not offer it. add_to_cart decides again.
        reason_code=find_block(dish, restaurant, profile, address.city),
    )
