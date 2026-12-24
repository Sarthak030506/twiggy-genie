"""Which Dishes a Customer cannot have, and every Reason Code a refusal can carry.

Search, the menu, the Cart and Orders all ask find_block().
"""

import uuid

from app.models import Dish, Profile, Restaurant

HIGH_VALUE_ABOVE = 2000  # whole rupees; an Order of exactly 2000 needs no acknowledgement

# The Reason Codes, each with the message a caller sees.
MESSAGES = {
    "ALLERGEN_BLOCKED": "This Dish contains an Allergen on your Profile.",
    "DIET_BLOCKED": "This Dish does not fit the Diet on your Profile.",
    "RESTAURANT_CLOSED": "This Restaurant is closed and is not taking Orders.",
    "OUTSIDE_CITY": "This Restaurant is not in the city of your Address.",
    "DIFFERENT_RESTAURANT": (
        "The Cart holds Dishes from another Restaurant. "
        "If the Customer agrees to lose them, send replace_cart as true."
    ),
    "EMPTY_CART": "The Cart is empty. Add a Dish first.",
    # The same answer for all three, so nobody learns that another Customer's id exists.
    "CONFIRMATION_INVALID": "There is no such Confirmation ID. Preview the Order to get one.",
    "CONFIRMATION_USED": (
        "This Confirmation ID has already placed an Order, given in order_id. "
        "Do not order again unless the Customer asks for a second Order."
    ),
    "CONFIRMATION_EXPIRED": "This Confirmation ID has expired. Preview the Order again.",
    "ADDRESS_CHANGED": "The Address changed after the Order Preview. Preview the Order again.",
    "CART_CHANGED": "The Cart or a price changed after the Order Preview. Preview the Order again.",
    "HIGH_VALUE_NOT_ACKNOWLEDGED": (
        f"The total is above Rs {HIGH_VALUE_ABOVE}. Ask the Customer to confirm this amount. "
        "If they agree, send acknowledge_high_value as true with the same Confirmation ID."
    ),
    "TOO_LATE_TO_CANCEL": "An Order can be cancelled only until the Restaurant starts cooking.",
}


class RefusedError(Exception):
    """A service refused the call. It carries a Reason Code and a message.

    `order_id` is only set for CONFIRMATION_USED: the Order that the Confirmation ID produced.
    """

    def __init__(
        self, reason_code: str, message: str | None = None, order_id: uuid.UUID | None = None
    ) -> None:
        self.reason_code = reason_code
        self.message = message or MESSAGES[reason_code]
        self.order_id = order_id
        super().__init__(f"{reason_code}: {self.message}")


def fits_diet(dish: Dish, diet: str) -> bool:
    if diet == "nonveg":
        return True
    if diet == "eggetarian":
        return dish.veg_type in ("veg", "egg")
    if diet == "jain":
        return dish.jain_friendly
    return dish.veg_type == "veg"  # veg, the strictest answer, is also what an unknown Diet gets


def find_block(dish: Dish, restaurant: Restaurant, profile: Profile, city: str) -> str | None:
    """The Reason Code that stops this Customer ordering this Dish, or None.

    `city` is the city of the Customer's Address. The first reason that applies is returned.
    """
    if set(dish.allergens) & set(profile.allergens):  # & keeps what is in both
        return "ALLERGEN_BLOCKED"
    if not fits_diet(dish, profile.diet):
        return "DIET_BLOCKED"
    if not restaurant.is_open:
        return "RESTAURANT_CLOSED"
    if restaurant.city != city:
        return "OUTSIDE_CITY"
    return None
