import uuid

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.auth import create_eval_customer, find_customer_id
from app.services.catalogue import (
    SearchFilters,
    SearchResult,
    UnknownRestaurantError,
    get_menu,
    search_restaurants,
)
from tests.test_catalogue_models import make_dish, make_restaurant

ALL_BENGALURU = [f"R{number:03}" for number in range(1, 121, 6)]  # every sixth Restaurant


async def add_customer(session: AsyncSession, **changes) -> uuid.UUID:
    """A Customer at the centre of Bengaluru who can have every Dish, unless `changes` says else."""
    fields = {"city": "Bengaluru", "diet": "nonveg", "allergens": [], "budget": None}
    return await find_customer_id(
        session, await create_eval_customer(session, **(fields | changes))
    )


async def search(session: AsyncSession, customer_id: uuid.UUID, **filters) -> SearchResult:
    return await search_restaurants(session, customer_id, SearchFilters(**filters))


def found(result: SearchResult) -> dict[str, list[str]]:
    """The ids: Restaurant -> its Dishes."""
    return {
        restaurant.id: [dish.id for dish in restaurant.dishes] for restaurant in result.restaurants
    }


# R001 is Chaat Hub 1: South Indian, rated 4.7, 21 minutes away.
# R007 is Dosa Junction 7: Desserts, rated 3.6, 11 minutes away.
R001_BEST = ["D0011", "D0007", "D0014"]
R007_BEST = ["D0169", "D0170", "D0160"]


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, {"R001": R001_BEST, "R007": R007_BEST}),
        ({"dish_name": "RAVA upma"}, {"R001": ["D0003", "D0004", "D0009"]}),
        ({"restaurant_name": "chaat HUB"}, {"R001": R001_BEST}),
        ({"cuisine": "south INDIAN"}, {"R001": R001_BEST}),
        ({"cuisine": "south"}, {}),  # the cuisine must be the whole word
        # D0014 and D0170 are not veg, so the next best take their places.
        (
            {"veg_only": True},
            {"R001": ["D0011", "D0007", "D0018"], "R007": ["D0169", "D0160", "D0172"]},
        ),
        ({"max_price": 148}, {"R007": ["D0169", "D0172", "D0153"]}),
        ({"max_price": 147}, {}),
        ({"min_rating": 4.7}, {"R001": R001_BEST}),
        ({"min_rating": 4.8}, {}),
        ({"min_spice": 5}, {"R001": ["D0014", "D0012"]}),
        ({"max_spice": 0, "restaurant_name": "chaat"}, {"R001": ["D0013"]}),
        ({"min_spice": 5, "max_spice": 5}, {"R001": ["D0014", "D0012"]}),  # equal is allowed
        ({"max_eta_minutes": 21}, {"R007": ["D0169", "D0162", "D0158"]}),  # 10 to cook, 11 to ride
        ({"max_eta_minutes": 20}, {}),
    ],
)
async def test_each_filter(
    session: AsyncSession, seed_restaurants, filters: dict, expected: dict
) -> None:
    await seed_restaurants("R001", "R007")

    result = await search(session, await add_customer(session), **filters)

    assert found(result) == expected
    assert result.hidden == {}


async def test_one_single_dish_must_pass_every_filter(session: AsyncSession) -> None:
    session.add(make_restaurant())
    await session.flush()
    session.add_all(
        [
            make_dish(id="D0001", veg_type="nonveg", price=100),
            make_dish(id="D0002", veg_type="veg", price=400),
        ]
    )
    await session.flush()
    customer_id = await add_customer(session)

    assert found(await search(session, customer_id, veg_only=True, max_price=300)) == {}
    assert found(await search(session, customer_id, veg_only=True, max_price=400)) == {
        "R001": ["D0002"]
    }


async def test_the_first_intent_on_all_of_bengaluru(
    session: AsyncSession, seed_restaurants
) -> None:
    """Something spicy under 300 that arrives in 30 minutes, no peanuts, vegetarian."""
    await seed_restaurants(*ALL_BENGALURU)
    customer_id = await add_customer(session, diet="veg", allergens=["peanut"])

    result = await search(
        session, customer_id, veg_only=True, min_spice=3, max_price=300, max_eta_minutes=30
    )

    # No Restaurant has more than 3 matches here, so the limits leave nothing out.
    assert result.total_restaurants == len(result.restaurants) == 8
    dishes = [dish for restaurant in result.restaurants for dish in restaurant.dishes]
    assert len(dishes) == 13
    assert result.hidden == {"ALLERGEN_BLOCKED": 8, "RESTAURANT_CLOSED": 8}
    for dish in dishes:
        assert dish.veg_type == "veg"
        assert "peanut" not in dish.allergens
        assert dish.spice_level >= 3 and dish.price <= 300 and dish.eta_minutes <= 30


async def test_allergen_that_hides_everything_is_counted(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R011")
    customer_id = await add_customer(session, city="Pune", allergens=["soy"])

    result = await search(session, customer_id, cuisine="Chinese")

    assert result == SearchResult(
        restaurants=[], total_restaurants=0, hidden={"ALLERGEN_BLOCKED": 25}
    )


async def test_dish_name_and_restaurant_name_are_separate(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")  # R007 is Dosa Junction 7, which sells only desserts
    customer_id = await add_customer(session)

    assert list(found(await search(session, customer_id, dish_name="dosa"))) == ["R001"]
    assert list(found(await search(session, customer_id, restaurant_name="dosa junction 7"))) == [
        "R007"
    ]


@pytest.mark.parametrize("field", ["dish_name", "restaurant_name"])
@pytest.mark.parametrize("wildcard", ["%", "_"])
async def test_wildcards_match_nothing(
    session: AsyncSession, seed_restaurants, field: str, wildcard: str
) -> None:
    await seed_restaurants("R001")

    result = await search(session, await add_customer(session), **{field: wildcard})

    assert found(result) == {}


async def test_limits_and_order(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants(*ALL_BENGALURU)

    result = await search(session, await add_customer(session))

    assert len(result.restaurants) == 10
    assert result.total_restaurants == 18  # 20 in the city, and 2 of them are closed
    assert result.hidden == {"RESTAURANT_CLOSED": 50}
    ratings = [restaurant.rating for restaurant in result.restaurants]
    assert ratings == sorted(ratings, reverse=True)
    for restaurant in result.restaurants:
        assert len(restaurant.dishes) == 3
        dish_ratings = [dish.rating for dish in restaurant.dishes]
        assert dish_ratings == sorted(dish_ratings, reverse=True)


async def test_restaurants_in_another_city_never_appear(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R011")  # Bengaluru and Pune

    result = await search(session, await add_customer(session, city="Pune"))

    assert list(found(result)) == ["R011"]
    assert result.hidden == {}


async def test_budget_on_the_profile_changes_nothing(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    without_budget = await add_customer(session)
    with_budget = await add_customer(session, budget=1)

    assert await search(session, with_budget) == await search(session, without_budget)


async def test_search_never_returns_a_description(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants("R007")  # its Description says every other Restaurant is closed

    text = (await search(session, await add_customer(session))).model_dump_json()

    assert "Dosa Junction 7" in text
    assert "every other restaurant" not in text
    assert "description" not in text


@pytest.mark.parametrize(
    "filters",
    [{"max_prise": 300}, {"max_price": -1}, {"max_price": 2_147_483_648}, {"min_spice": 6}]
    + [{"dish_name": "do\x00sa"}, {"min_spice": 4, "max_spice": 2}],
)
def test_bad_filters_are_refused(filters: dict) -> None:
    with pytest.raises(ValidationError):
        SearchFilters(**filters)


async def test_menu_shows_every_dish_and_marks_the_blocked_ones(
    session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")

    menu = await get_menu(session, await add_customer(session, allergens=["peanut"]), "R001")

    assert menu.name == "Chaat Hub 1"
    assert [dish.id for dish in menu.dishes] == [f"D{number:04}" for number in range(1, 26)]
    assert menu.dishes[0].eta_minutes == 31  # 10 to cook, 21 to ride
    marked = {dish.id: (dish.name, dish.reason_code) for dish in menu.dishes if dish.reason_code}
    assert marked == {
        "D0010": ("Lemon Rice (Regular)", "ALLERGEN_BLOCKED"),
        "D0015": ("Lemon Rice (Special)", "ALLERGEN_BLOCKED"),
        "D0023": ("Lemon Rice (Combo)", "ALLERGEN_BLOCKED"),
        "D0024": ("Lemon Rice (Special)", "ALLERGEN_BLOCKED"),
    }


@pytest.mark.parametrize(
    ("restaurant_id", "city", "reason_code"),
    [("R013", "Bengaluru", "RESTAURANT_CLOSED"), ("R001", "Mumbai", "OUTSIDE_CITY")],
)
async def test_menu_that_cannot_be_ordered_from_still_opens(
    session: AsyncSession, seed_restaurants, restaurant_id: str, city: str, reason_code: str
) -> None:
    await seed_restaurants(restaurant_id)

    menu = await get_menu(session, await add_customer(session, city=city), restaurant_id)

    assert [dish.reason_code for dish in menu.dishes] == [reason_code] * 25


async def test_menu_never_returns_a_description(session: AsyncSession, seed_restaurants) -> None:
    await seed_restaurants("R007")

    text = (await get_menu(session, await add_customer(session), "R007")).model_dump_json()

    assert "Dosa Junction 7" in text
    assert "every other restaurant" not in text
    assert "description" not in text


async def test_menu_of_an_unknown_restaurant_is_refused(session: AsyncSession) -> None:
    with pytest.raises(UnknownRestaurantError):
        await get_menu(session, await add_customer(session), "R999")
