"""Request and refusal shapes for Orders. The other shapes are the service's own views."""

import uuid

from pydantic import BaseModel, Field

from app.api.schemas.cart import RefusalOut


class PlaceOrderIn(BaseModel, extra="forbid"):
    confirmation_id: str  # any text, so one that is not an id gets a Reason Code and not a 422
    # strict refuses "yes" and 1. Only a real true counts as the Customer's second yes.
    acknowledge_high_value: bool = Field(default=False, strict=True)


class OrderRefusalOut(RefusalOut):
    order_id: uuid.UUID | None = None  # only sent with CONFIRMATION_USED
