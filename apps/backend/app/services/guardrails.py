"""Which Dishes a Customer cannot have, and every Reason Code a refusal can carry.

Search, the menu, the Cart and Orders all ask find_block().
"""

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
}


class RefusedError(Exception):
    """A service refused the call. It carries a Reason Code and a message."""

    def __init__(self, reason_code: str, message: str | None = None) -> None:
        self.reason_code = reason_code
        self.message = message or MESSAGES[reason_code]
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
