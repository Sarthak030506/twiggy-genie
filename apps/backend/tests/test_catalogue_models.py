import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dish, Restaurant


def make_restaurant(**changes) -> Restaurant:
    fields = {
        "id": "R001",
        "name": "Chaat Hub 1",
        "city": "Bengaluru",
        "cuisine": "South Indian",
        "description": "South Indian favourites in Bengaluru, cooked fresh.",
        "lat": 13.04221,
        "lng": 77.61355,
        "rating": 4.7,
        "open_hours": "10:00-23:00",
        "is_open": True,
        "price_band": 2,
    }
    return Restaurant(**(fields | changes))


def make_dish(**changes) -> Dish:
    fields = {
        "id": "D0001",
        "restaurant_id": "R001",
        "name": "Mysore Masala Dosa",
        "veg_type": "veg",
        "jain_friendly": False,
        "spice_level": 4,
        "allergens": [],
        "price": 343,
        "prep_minutes": 10,
        "rating": 4.1,
    }
    return Dish(**(fields | changes))


async def test_dish_keeps_spice_level_zero_and_allergens(session: AsyncSession) -> None:
    session.add(make_restaurant())
    await session.flush()
    session.add(make_dish(spice_level=0, allergens=["dairy", "tree_nut"]))
    await session.flush()
    session.expire_all()  # forget the objects in memory, so the next read comes from Postgres

    dish = await session.get_one(Dish, "D0001")

    assert dish.spice_level == 0
    assert dish.allergens == ["dairy", "tree_nut"]


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"veg_type": "vegan"}, "ck_dishes_veg_type"),
        ({"allergens": ["dairy", "peanuts"]}, "ck_dishes_allergens"),
        ({"restaurant_id": "R999"}, "fk_dishes_restaurant_id"),
    ],
)
async def test_dish_with_unknown_value_is_refused(
    session: AsyncSession, changes: dict, constraint: str
) -> None:
    session.add(make_restaurant())
    await session.flush()
    session.add(make_dish(**changes))

    with pytest.raises(IntegrityError, match=constraint):
        await session.flush()
