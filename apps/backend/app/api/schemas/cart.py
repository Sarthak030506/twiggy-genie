"""Request and refusal shapes for the Cart. The Cart itself is the service's CartView."""

from pydantic import BaseModel, Field

from app.services.cart import MAX_QUANTITY


class CartItemIn(BaseModel, extra="forbid"):
    # strict refuses other types. Without it, false would be read as 0 and remove the Dish.
    quantity: int = Field(strict=True, ge=0, le=MAX_QUANTITY)  # the final number; 0 removes
    replace_cart: bool = Field(default=False, strict=True)


class RefusalOut(BaseModel):
    reason_code: str
    message: str
