"""Request and refusal shapes for the Cart. The Cart itself is the service's CartView."""

from pydantic import BaseModel, Field

from app.services.cart import MAX_QUANTITY


class CartItemIn(BaseModel, extra="forbid"):
    quantity: int = Field(ge=0, le=MAX_QUANTITY)  # the final number; 0 removes the Dish
    replace_cart: bool = False


class RefusalOut(BaseModel):
    reason_code: str
    message: str
