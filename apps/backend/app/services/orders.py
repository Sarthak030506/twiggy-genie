"""From a Cart to an Order: the Order Preview and its Confirmation ID."""

import uuid
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Address, OrderPreview
from app.services.cart import CartView, view_cart
from app.services.guardrails import HIGH_VALUE_ABOVE, MESSAGES, RefusedError
from app.services.profile import get_profile

CONFIRMATION_MINUTES = 10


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
    cart = await view_cart(session, customer_id)
    if not cart.items:
        raise RefusedError("EMPTY_CART")
    refuse_blocked_dishes(cart)

    profile, address = await get_profile(session, customer_id)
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
