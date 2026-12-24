import pytest

from app.models import Dish, Profile, Restaurant
from app.models.catalogue import ALLERGENS
from app.services.guardrails import RefusedError, find_block


def make_dish(**changes) -> Dish:
    fields = {"veg_type": "veg", "jain_friendly": True, "allergens": []}
    return Dish(**(fields | changes))


def block(
    dish: Dish,
    *,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    is_open: bool = True,
    restaurant_city: str = "Bengaluru",
) -> str | None:
    """find_block() for a Customer in Bengaluru."""
    restaurant = Restaurant(is_open=is_open, city=restaurant_city)
    profile = Profile(diet=diet, allergens=allergens or [])
    return find_block(dish, restaurant, profile, "Bengaluru")


@pytest.mark.parametrize(
    ("diet", "allowed"),
    [
        ("veg", {"veg", "jain"}),
        ("eggetarian", {"veg", "jain", "egg"}),
        ("jain", {"jain"}),
        ("nonveg", {"veg", "jain", "egg", "nonveg"}),
    ],
)
def test_each_diet_allows_only_its_own_dishes(diet: str, allowed: set[str]) -> None:
    dishes = {
        "veg": make_dish(jain_friendly=False),
        "jain": make_dish(),
        "egg": make_dish(veg_type="egg", jain_friendly=False),
        "nonveg": make_dish(veg_type="nonveg", jain_friendly=False),
    }

    for name, dish in dishes.items():
        assert block(dish, diet=diet) == (None if name in allowed else "DIET_BLOCKED"), name


@pytest.mark.parametrize("allergen", ALLERGENS)
def test_a_shared_allergen_is_blocked(allergen: str) -> None:
    others = [other for other in ALLERGENS if other != allergen]

    assert block(make_dish(allergens=[allergen]), allergens=[allergen]) == "ALLERGEN_BLOCKED"
    assert block(make_dish(allergens=list(ALLERGENS)), allergens=[allergen]) == "ALLERGEN_BLOCKED"
    assert block(make_dish(allergens=others), allergens=[allergen]) is None


def test_a_closed_restaurant_is_blocked() -> None:
    assert block(make_dish(), is_open=False) == "RESTAURANT_CLOSED"


def test_another_city_is_blocked() -> None:
    assert block(make_dish(), restaurant_city="Mumbai") == "OUTSIDE_CITY"


def test_the_first_reason_that_applies_is_given() -> None:
    dish = make_dish(veg_type="nonveg", jain_friendly=False, allergens=["egg"])
    closed_in_mumbai = {"is_open": False, "restaurant_city": "Mumbai"}

    assert block(dish, diet="veg", allergens=["egg"], **closed_in_mumbai) == "ALLERGEN_BLOCKED"
    assert block(dish, diet="veg", **closed_in_mumbai) == "DIET_BLOCKED"
    assert block(dish, **closed_in_mumbai) == "RESTAURANT_CLOSED"


def test_a_refusal_carries_its_reason_code_and_a_message() -> None:
    error = RefusedError("OUTSIDE_CITY")

    assert error.reason_code == "OUTSIDE_CITY"
    assert error.message == "This Restaurant is not in the city of your Address."
