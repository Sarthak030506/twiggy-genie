import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Address, Profile
from app.services.areas import UnknownCityError
from app.services.auth import find_customer_id
from app.services.profile import get_profile, update_profile
from tests.test_auth_service import sign_up_asha

NEW_ADDRESS = {"city": "Mumbai", "area": "Powai", "street": "Flat 9, Lake Road"}


async def new_customer(session: AsyncSession, **changes) -> uuid.UUID:
    return await find_customer_id(session, await sign_up_asha(session, **changes))


async def stored(session: AsyncSession, model: type[Profile] | type[Address]) -> list[dict]:
    """The rows as Postgres has them, not the objects in memory."""
    rows = await session.execute(select(model.__table__))
    return [dict(row) for row in rows.mappings()]


async def test_get_profile_returns_the_profile_and_current_address(session: AsyncSession) -> None:
    profile, address = await get_profile(session, await new_customer(session))

    assert (profile.diet, profile.allergens, profile.budget) == ("veg", ["peanut"], 500)
    assert address.text == "Flat 4, 12th Main, Indiranagar"


async def test_changing_allergens_leaves_the_rest_alone(session: AsyncSession) -> None:
    customer_id = await new_customer(session)
    [before] = await stored(session, Profile)

    await update_profile(session, customer_id, {"allergens": ["dairy", "egg"]})

    assert await stored(session, Profile) == [before | {"allergens": ["dairy", "egg"]}]


async def test_null_budget_clears_it(session: AsyncSession) -> None:
    customer_id = await new_customer(session)
    [before] = await stored(session, Profile)

    await update_profile(session, customer_id, {"budget": None})

    assert await stored(session, Profile) == [before | {"budget": None}]


async def test_changed_address_is_a_new_row(session: AsyncSession) -> None:
    customer_id = await new_customer(session)
    [old_address] = await stored(session, Address)

    _, address = await update_profile(session, customer_id, {"address": NEW_ADDRESS})

    rows = {row["id"]: row for row in await stored(session, Address)}
    assert len(rows) == 2
    assert rows[old_address["id"]] == old_address
    assert rows[address.id] == {
        "id": address.id,
        "customer_id": customer_id,
        "city": "Mumbai",
        "text": "Flat 9, Lake Road, Powai",
        "lat": 19.1176,
        "lng": 72.9060,
    }
    [profile] = await stored(session, Profile)
    assert profile["address_id"] == address.id


async def test_changed_address_saves_our_spelling_of_the_city(session: AsyncSession) -> None:
    customer_id = await new_customer(session)

    _, address = await update_profile(
        session, customer_id, {"address": NEW_ADDRESS | {"city": "mumbai"}}
    )

    assert (address.city, address.lat, address.lng) == ("Mumbai", 19.1176, 72.9060)


async def test_update_with_an_unknown_city_changes_nothing(session: AsyncSession) -> None:
    customer_id = await new_customer(session)
    before = await stored(session, Profile)

    with pytest.raises(UnknownCityError):
        await update_profile(
            session, customer_id, {"diet": "jain", "address": NEW_ADDRESS | {"city": "Atlantis"}}
        )
    await session.commit()  # even a later commit has nothing to save

    assert await stored(session, Profile) == before
    assert len(await stored(session, Address)) == 1


async def test_update_leaves_another_customers_profile_alone(session: AsyncSession) -> None:
    asha = await new_customer(session)
    ravi = await new_customer(session, email="ravi@example.com")
    before = {row["customer_id"]: row for row in await stored(session, Profile)}

    await update_profile(session, asha, {"diet": "jain", "address": NEW_ADDRESS})

    after = {row["customer_id"]: row for row in await stored(session, Profile)}
    assert after[asha]["diet"] == "jain"
    assert after[ravi] == before[ravi]
