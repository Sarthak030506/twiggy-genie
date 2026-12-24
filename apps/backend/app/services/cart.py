"""A Customer's Cart: Dishes from one Restaurant, checked before they go in."""

import uuid

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Cart, CartItem, Dish, Restaurant
from app.services.eta import travel_minutes
from app.services.guardrails import RefusedError, find_block
from app.services.profile import get_profile

MAX_QUANTITY = 50  # of one Dish


class UnknownDishError(Exception):
    """No Dish has this id."""


class CartItemView(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    reason_code: str | None  # set if the Dish became blocked after it was added


class CartView(BaseModel):
    restaurant_id: str | None  # an empty Cart has no Restaurant and no ETA
    restaurant_name: str | None
    items: list[CartItemView]
    total: int  # whole rupees
    eta_minutes: int | None


async def view_cart(session: AsyncSession, customer_id: uuid.UUID) -> CartView:
    query = (
        select(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(CartItem.customer_id == customer_id)
        .order_by(Dish.id)
    )
    rows = (await session.execute(query)).all()
    if not rows:
        return CartView(
            restaurant_id=None, restaurant_name=None, items=[], total=0, eta_minutes=None
        )

    profile, address = await get_profile(session, customer_id)
    restaurant = rows[0].Restaurant  # every Cart Item is from the same one
    travel = travel_minutes(restaurant.lat, restaurant.lng, address.lat, address.lng)
    return CartView(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=[
            CartItemView(
                dish_id=dish.id,
                name=dish.name,
                unit_price=dish.price,
                quantity=item.quantity,
                reason_code=find_block(dish, restaurant, profile, address.city),
            )
            for item, dish, _ in rows
        ],
        total=sum(dish.price * item.quantity for item, dish, _ in rows),
        eta_minutes=max(dish.prep_minutes for _, dish, _ in rows) + travel,
    )


async def lock_cart(session: AsyncSession, customer_id: uuid.UUID) -> Cart:
    """The Customer's Cart row. A second call for it waits here until the first one is finished."""
    # Signup makes no Cart row. If two first calls both insert it, on_conflict lets both carry on.
    await session.execute(insert(Cart).values(customer_id=customer_id).on_conflict_do_nothing())
    query = select(Cart).where(Cart.customer_id == customer_id).with_for_update()
    # populate_existing takes the values just read, even if this session already held the row.
    rows = await session.scalars(query, execution_options={"populate_existing": True})
    return rows.one()


async def set_cart_item(
    session: AsyncSession,
    customer_id: uuid.UUID,
    dish_id: str,
    quantity: int,
    replace_cart: bool = False,
) -> CartView:
    """`quantity` is the final number of this Dish, not how many to add. 0 removes it.

    `replace_cart` lets a Dish from another Restaurant empty the Cart first. Otherwise it does
    nothing.
    """
    if not 0 <= quantity <= MAX_QUANTITY:
        raise ValueError(f"quantity must be from 0 to {MAX_QUANTITY}")
    dish = await session.get(Dish, dish_id)
    if dish is None:
        raise UnknownDishError(f"There is no Dish {dish_id}")

    if quantity == 0:
        await remove_dish(session, customer_id, dish)
    else:
        await put_dish(session, customer_id, dish, quantity, replace_cart)
    await session.commit()  # this also releases the lock
    return await view_cart(session, customer_id)


async def remove_dish(session: AsyncSession, customer_id: uuid.UUID, dish: Dish) -> None:
    """No Guardrail is asked, so a Dish that became blocked can always be removed."""
    cart = await lock_cart(session, customer_id)
    await session.execute(
        delete(CartItem).where(CartItem.customer_id == customer_id, CartItem.dish_id == dish.id)
    )
    items_left = await session.scalars(
        select(CartItem.dish_id).where(CartItem.customer_id == customer_id)
    )
    if items_left.first() is None:
        cart.restaurant_id = None  # or a Dish from any other Restaurant would be refused


async def put_dish(
    session: AsyncSession, customer_id: uuid.UUID, dish: Dish, quantity: int, replace_cart: bool
) -> None:
    # Checked before the Cart is touched, so a blocked Dish can never cost the Customer their Cart.
    restaurant = await session.get_one(Restaurant, dish.restaurant_id)
    profile, address = await get_profile(session, customer_id)
    reason_code = find_block(dish, restaurant, profile, address.city)
    if reason_code:
        raise RefusedError(reason_code)

    cart = await lock_cart(session, customer_id)
    if cart.restaurant_id not in (None, dish.restaurant_id):
        if not replace_cart:
            raise RefusedError("DIFFERENT_RESTAURANT")
        await session.execute(delete(CartItem).where(CartItem.customer_id == customer_id))
    cart.restaurant_id = dish.restaurant_id
    # merge updates the row with this key, or adds it if there is none.
    await session.merge(CartItem(customer_id=customer_id, dish_id=dish.id, quantity=quantity))
