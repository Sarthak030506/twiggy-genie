"""From a Cart to an Order: previewing, placing, reading and cancelling."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import open_session
from app.core.settings import get_settings
from app.models import Address, CartItem, Order, OrderItem, OrderPreview, Restaurant
from app.services.cart import CartView, lock_cart, view_cart
from app.services.guardrails import HIGH_VALUE_ABOVE, MESSAGES, RefusedError
from app.services.profile import get_profile
from app.services.simulator import order_status, status_times

CONFIRMATION_MINUTES = 10
CAN_CANCEL = ("PLACED", "ACCEPTED")  # from PREPARING on, food would be wasted
ON_THE_WAY = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY")
CHECK_SECONDS = 2  # how long follow_order waits before it looks at the Order again


class UnknownOrderError(Exception):
    """This Customer has no Order with this id. Another Customer's Order gives the same error."""


class OrderItemView(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int


class PreviewWarning(BaseModel):
    code: str
    message: str


class OrderPreviewView(BaseModel):
    confirmation_id: uuid.UUID
    expires_at: datetime
    restaurant_name: str
    items: list[OrderItemView]
    address: str  # shown to the Customer, never taken from the caller
    total: int  # whole rupees
    eta_minutes: int
    needs_high_value_acknowledgement: bool
    warnings: list[PreviewWarning]  # these do not stop the Order


class OrderView(BaseModel):
    order_id: uuid.UUID
    status: str
    restaurant_name: str
    items: list[OrderItemView]
    address: str
    total: int  # whole rupees
    eta_minutes: int  # counted from placed_at
    placed_at: datetime
    cancelled_at: datetime | None


class OrderUpdate(BaseModel):
    """That an Order reached an Order Status, and when."""

    order_id: uuid.UUID
    restaurant_name: str
    status: str
    at: datetime


def parse_id(text: str) -> uuid.UUID | None:
    """None if this is not an id at all. Sending such a text to Postgres would give an error."""
    try:
        return uuid.UUID(text)
    except ValueError:
        return None


def address_text(address: Address) -> str:
    return f"{address.text}, {address.city}"


def freeze_items(cart: CartView) -> list[dict]:
    """The Cart Items as an Order Preview stores them, always in the same order."""
    items = [
        OrderItemView(
            dish_id=item.dish_id,
            name=item.name,
            unit_price=item.unit_price,
            quantity=item.quantity,
        ).model_dump()
        for item in cart.items
    ]
    return sorted(items, key=lambda item: item["dish_id"])


def refuse_blocked_dishes(cart: CartView) -> None:
    """A Dish can become blocked after it was added, so the Cart is checked again each time."""
    for item in cart.items:
        if item.reason_code:
            message = f"{item.name} cannot be ordered. {MESSAGES[item.reason_code]}"
            raise RefusedError(item.reason_code, message)


def find_warnings(total: int, budget: int | None) -> list[PreviewWarning]:
    if budget is None or total <= budget:
        return []
    message = f"The total of Rs {total} is above the Budget of Rs {budget} on your Profile."
    return [PreviewWarning(code="OVER_BUDGET", message=message)]


async def preview_order(session: AsyncSession, customer_id: uuid.UUID) -> OrderPreviewView:
    """Saves a frozen copy of the Cart. Its id is the Confirmation ID. The Cart is not changed."""
    # Read first and kept, so view_cart works out the ETA for this same Address. Read afterwards, it
    # could be a new Address that was saved in between.
    profile, address = await get_profile(session, customer_id)
    cart = await view_cart(session, customer_id)
    if not cart.items:
        raise RefusedError("EMPTY_CART")
    refuse_blocked_dishes(cart)

    now = datetime.now(UTC)
    preview = OrderPreview(
        customer_id=customer_id,
        restaurant_id=cart.restaurant_id,
        address_id=address.id,
        items=freeze_items(cart),
        total=cart.total,
        eta_minutes=cart.eta_minutes,
        created_at=now,
        expires_at=now + timedelta(minutes=CONFIRMATION_MINUTES),
    )
    session.add(preview)
    await session.commit()
    return OrderPreviewView(
        confirmation_id=preview.id,
        expires_at=preview.expires_at,
        restaurant_name=cart.restaurant_name,
        items=preview.items,
        address=address_text(address),
        total=preview.total,
        eta_minutes=preview.eta_minutes,
        needs_high_value_acknowledgement=preview.total > HIGH_VALUE_ABOVE,
        warnings=find_warnings(preview.total, profile.budget),
    )


async def place_order(
    session: AsyncSession,
    customer_id: uuid.UUID,
    confirmation_id: str,
    acknowledge_high_value: bool = False,
) -> OrderView:
    """Turns an Order Preview into an Order and empties the Cart. A refusal changes nothing.

    `acknowledge_high_value` says that the Customer agreed a second time, to a high total.
    """
    # Locked before anything is read, so a second call with the same Confirmation ID waits here and
    # then finds it used.
    cart_row = await lock_cart(session, customer_id)
    preview = await find_usable_preview(session, customer_id, confirmation_id)
    await refuse_if_changed(session, customer_id, preview)
    # Last, so the Customer is never asked twice about an Order that would fail anyway.
    if preview.total > HIGH_VALUE_ABOVE and not acknowledge_high_value:
        raise RefusedError("HIGH_VALUE_NOT_ACKNOWLEDGED")

    now = datetime.now(UTC)
    order = Order(
        customer_id=customer_id,
        order_preview_id=preview.id,
        restaurant_id=preview.restaurant_id,
        address_id=preview.address_id,
        total=preview.total,
        eta_minutes=preview.eta_minutes,
        placed_at=now,
    )
    session.add(order)
    await session.flush()  # the Order row must exist before its Order Items point to it
    session.add_all(OrderItem(order_id=order.id, **item) for item in preview.items)
    preview.used_at = now
    await session.execute(delete(CartItem).where(CartItem.customer_id == customer_id))
    cart_row.restaurant_id = None  # or a Dish from any other Restaurant would be refused
    await session.commit()  # all of it together; this also releases the lock
    return await build_order_view(session, order)


async def find_usable_preview(
    session: AsyncSession, customer_id: uuid.UUID, confirmation_id: str
) -> OrderPreview:
    preview_id = parse_id(confirmation_id)
    preview = await session.get(OrderPreview, preview_id) if preview_id else None
    if preview is None or preview.customer_id != customer_id:
        raise RefusedError("CONFIRMATION_INVALID")
    # Asked before the expiry and the Cart. Otherwise a caller whose first reply was lost would hear
    # "expired" or "the Cart changed", and might order a second meal.
    if preview.used_at is not None:
        order_id = await session.scalar(
            select(Order.id).where(Order.order_preview_id == preview.id)
        )
        raise RefusedError("CONFIRMATION_USED", order_id=order_id)
    if preview.expires_at <= datetime.now(UTC):
        raise RefusedError("CONFIRMATION_EXPIRED")
    return preview


async def refuse_if_changed(
    session: AsyncSession, customer_id: uuid.UUID, preview: OrderPreview
) -> None:
    """The Customer agreed to the Order Preview, so the Cart and the Address must still match it."""
    profile, _ = await get_profile(session, customer_id)
    if profile.address_id != preview.address_id:
        raise RefusedError("ADDRESS_CHANGED")
    cart = await view_cart(session, customer_id)
    if freeze_items(cart) != preview.items:
        raise RefusedError("CART_CHANGED")
    refuse_blocked_dishes(cart)


def current_status(order: Order) -> str:
    speed = get_settings().simulator_speed
    now = datetime.now(UTC)
    return order_status(order.placed_at, order.eta_minutes, order.cancelled_at, now, speed)


async def build_order_view(session: AsyncSession, order: Order) -> OrderView:
    restaurant = await session.get_one(Restaurant, order.restaurant_id)
    address = await session.get_one(Address, order.address_id)
    items = await session.scalars(
        select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.dish_id)
    )
    return OrderView(
        order_id=order.id,
        status=current_status(order),
        restaurant_name=restaurant.name,
        items=[
            OrderItemView(
                dish_id=item.dish_id,
                name=item.name,
                unit_price=item.unit_price,
                quantity=item.quantity,
            )
            for item in items
        ],
        address=address_text(address),
        total=order.total,
        eta_minutes=order.eta_minutes,
        placed_at=order.placed_at,
        cancelled_at=order.cancelled_at,
    )


async def find_order(
    session: AsyncSession, customer_id: uuid.UUID, order_id: str, lock: bool = False
) -> Order:
    # For a text that is not an id, parse_id gives None, and no Order has a blank id.
    query = select(Order).where(Order.id == parse_id(order_id), Order.customer_id == customer_id)
    if lock:
        query = query.with_for_update()
    # populate_existing takes the values just read, even if this session already held the row.
    order = await session.scalar(query, execution_options={"populate_existing": True})
    if order is None:
        raise UnknownOrderError(f"There is no Order {order_id}")
    return order


async def get_order(session: AsyncSession, customer_id: uuid.UUID, order_id: str) -> OrderView:
    return await build_order_view(session, await find_order(session, customer_id, order_id))


async def follow_order(customer_id: uuid.UUID, order_id: str) -> AsyncGenerator[OrderView]:
    """Gives the Order at once, then after each change of its Order Status, until it has ended.

    This can take minutes, so it opens a short session for each look and holds none in between.
    """
    sent = None  # the Order Status that the caller has seen
    while sent is None or sent in ON_THE_WAY:
        if sent is not None:
            await asyncio.sleep(CHECK_SECONDS)
        async with open_session() as session:
            order = await find_order(session, customer_id, order_id)
            if current_status(order) == sent:
                continue
            view = await build_order_view(session, order)
        sent = view.status
        yield view


async def track_orders(
    session: AsyncSession, customer_id: uuid.UUID, order_id: str | None = None
) -> list[OrderView]:
    """Without an id: every Order on the way, newest first, or only the latest if none is."""
    if order_id is not None:
        return [await get_order(session, customer_id, order_id)]
    query = select(Order).where(Order.customer_id == customer_id).order_by(Order.placed_at.desc())
    # populate_existing takes the values just read, even if this session already held the rows.
    rows = await session.scalars(query, execution_options={"populate_existing": True})
    orders = rows.all()
    # Order Status is not stored, so Postgres cannot filter by it.
    on_the_way = [order for order in orders if current_status(order) in ON_THE_WAY]
    # An empty list counts as false. orders[:1] is also empty for a Customer who never ordered.
    return [await build_order_view(session, order) for order in on_the_way or orders[:1]]


async def find_order_updates(
    session: AsyncSession, customer_id: uuid.UUID, order_ids: list[str]
) -> list[OrderUpdate]:
    """What has happened to these Orders so far, the oldest first. Nothing of this is stored."""
    ids = [parse_id(order_id) for order_id in order_ids]
    query = (
        select(Order, Restaurant.name)
        .join(Restaurant, Restaurant.id == Order.restaurant_id)
        .where(Order.id.in_(ids), Order.customer_id == customer_id)
    )
    # populate_existing takes the values just read, even if this session already held the rows.
    rows = await session.execute(query, execution_options={"populate_existing": True})
    now, speed = datetime.now(UTC), get_settings().simulator_speed
    updates = [
        OrderUpdate(order_id=order.id, restaurant_name=name, status=status, at=at)
        for order, name in rows
        for status, at in status_times(
            order.placed_at, order.eta_minutes, order.cancelled_at, now, speed
        )
    ]
    return sorted(updates, key=lambda update: update.at)


async def cancel_order(session: AsyncSession, customer_id: uuid.UUID, order_id: str) -> OrderView:
    """Cancelling a cancelled Order returns it unchanged. The Cart is not filled again."""
    # The lock makes a second cancel wait here, so it finds cancelled_at set and leaves it alone.
    order = await find_order(session, customer_id, order_id, lock=True)
    if order.cancelled_at is None:
        status = current_status(order)
        if status not in CAN_CANCEL:
            message = f"{MESSAGES['TOO_LATE_TO_CANCEL']} This one is {status}."
            raise RefusedError("TOO_LATE_TO_CANCEL", message)
        order.cancelled_at = datetime.now(UTC)
    await session.commit()  # this also releases the lock
    return await build_order_view(session, order)
