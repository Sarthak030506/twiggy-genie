from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Address, BearerToken, Customer, Profile
from app.services.areas import UnknownAreaError
from app.services.auth import EmailTakenError, hash_token, password_hasher, sign_up

PASSWORD = "correct horse"


async def sign_up_asha(session: AsyncSession, **changes) -> str:
    fields = {
        "email": "asha@example.com",
        "password": PASSWORD,
        "city": "Bengaluru",
        "area": "Indiranagar",
        "street": "Flat 4, 12th Main",
        "diet": "veg",
        "allergens": ["peanut"],
        "budget": 500,
    }
    return await sign_up(session, **(fields | changes))


async def count_rows(session: AsyncSession, model: type) -> int:
    return await session.scalar(select(func.count()).select_from(model))


async def test_sign_up_saves_all_four_rows(session: AsyncSession) -> None:
    token = await sign_up_asha(session)
    session.expire_all()  # forget the objects in memory, so the next reads come from Postgres

    customer = (await session.scalars(select(Customer))).one()
    address = (await session.scalars(select(Address))).one()
    profile = (await session.scalars(select(Profile))).one()
    bearer_token = (await session.scalars(select(BearerToken))).one()

    assert customer.email == "asha@example.com"
    assert address.customer_id == customer.id
    assert (address.city, address.text) == ("Bengaluru", "Flat 4, 12th Main, Indiranagar")
    assert (address.lat, address.lng) == (12.9784, 77.6408)
    assert (profile.customer_id, profile.address_id) == (customer.id, address.id)
    assert (profile.diet, profile.allergens, profile.budget) == ("veg", ["peanut"], 500)
    assert bearer_token.customer_id == customer.id
    assert bearer_token.token_hash == hash_token(token)


async def test_password_and_token_are_stored_only_as_hashes(session: AsyncSession) -> None:
    token = await sign_up_asha(session)

    customer = (await session.scalars(select(Customer))).one()
    bearer_token = (await session.scalars(select(BearerToken))).one()

    assert customer.password_hash.startswith("$argon2id$")
    assert PASSWORD not in customer.password_hash
    assert password_hasher.verify(customer.password_hash, PASSWORD)
    assert token not in bearer_token.token_hash


async def test_token_expires_in_30_days(session: AsyncSession) -> None:
    before = datetime.now(UTC)
    await sign_up_asha(session)
    after = datetime.now(UTC)

    expires_at = await session.scalar(select(BearerToken.expires_at))

    assert before + timedelta(days=30) <= expires_at <= after + timedelta(days=30)


async def test_repeated_email_in_other_capitals_is_refused(session: AsyncSession) -> None:
    await sign_up_asha(session)

    with pytest.raises(EmailTakenError):
        await sign_up_asha(session, email="Asha@Example.com")

    assert await count_rows(session, Customer) == 1


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"area": "Bandra West"}, UnknownAreaError),  # fails after the Customer is flushed
        ({"diet": "vegan"}, IntegrityError),  # fails after the Address is flushed too
    ],
)
async def test_sign_up_that_fails_part_way_leaves_no_rows(
    session: AsyncSession, changes: dict, error: type[Exception]
) -> None:
    with pytest.raises(error):
        await sign_up_asha(session, **changes)
    await session.rollback()  # what closing the session does at the end of a request

    for model in (Customer, Address, Profile, BearerToken):
        assert await count_rows(session, model) == 0
