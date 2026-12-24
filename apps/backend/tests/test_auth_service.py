from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Address, BearerToken, Customer, Profile
from app.services.areas import CITY_CENTRES, UnknownCityError
from app.services.auth import (
    EmailTakenError,
    LoginFailedError,
    create_eval_customer,
    find_customer_id,
    hash_token,
    log_in,
    log_out,
    password_hasher,
    sign_up,
)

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


async def test_sign_up_saves_our_spelling_of_the_city(session: AsyncSession) -> None:
    await sign_up_asha(session, city=" bengaluru ")

    address = (await session.scalars(select(Address))).one()

    assert address.city == "Bengaluru"
    assert (address.lat, address.lng) == (12.9784, 77.6408)  # still Indiranagar's own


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
        ({"city": "Atlantis"}, UnknownCityError),  # fails after the Customer is flushed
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


async def make_eval_customer(session: AsyncSession, **changes) -> str:
    fields = {"city": "Pune", "diet": "jain", "allergens": ["dairy"], "budget": 400}
    return await create_eval_customer(session, **(fields | changes))


async def test_eval_customer_has_all_four_rows(session: AsyncSession) -> None:
    token = await make_eval_customer(session)
    session.expire_all()  # forget the objects in memory, so the next reads come from Postgres

    customer = (await session.scalars(select(Customer))).one()
    address = (await session.scalars(select(Address))).one()
    profile = (await session.scalars(select(Profile))).one()
    bearer_token = (await session.scalars(select(BearerToken))).one()

    assert (customer.email, customer.password_hash) == (None, None)
    assert address.customer_id == customer.id
    assert (address.city, address.text) == ("Pune", "City centre")
    assert (address.lat, address.lng) == CITY_CENTRES["Pune"]
    assert (profile.customer_id, profile.address_id) == (customer.id, address.id)
    assert (profile.diet, profile.allergens, profile.budget) == ("jain", ["dairy"], 400)
    assert bearer_token.customer_id == customer.id
    assert bearer_token.token_hash == hash_token(token)
    assert bearer_token.expires_at is None


async def test_eval_customer_gets_our_spelling_of_the_city(session: AsyncSession) -> None:
    await make_eval_customer(session, city="bengaluru")

    assert await session.scalar(select(Address.city)) == "Bengaluru"


async def test_eval_customer_may_have_no_budget(session: AsyncSession) -> None:
    await make_eval_customer(session, budget=None)

    assert (await session.scalars(select(Profile.budget))).all() == [None]


async def test_same_eval_request_twice_creates_two_customers(session: AsyncSession) -> None:
    first = await find_customer_id(session, await make_eval_customer(session))
    second = await find_customer_id(session, await make_eval_customer(session))

    assert None not in (first, second)
    assert first != second


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"city": "Atlantis"}, UnknownCityError),
        ({"diet": "vegan"}, IntegrityError),  # fails after the Customer and Address are flushed
    ],
)
async def test_eval_customer_that_fails_part_way_leaves_no_rows(
    session: AsyncSession, changes: dict, error: type[Exception]
) -> None:
    with pytest.raises(error):
        await make_eval_customer(session, **changes)
    await session.rollback()  # what closing the session does at the end of a request

    for model in (Customer, Address, Profile, BearerToken):
        assert await count_rows(session, model) == 0


async def test_token_finds_its_own_customer(session: AsyncSession) -> None:
    asha_token = await sign_up_asha(session)
    ravi_token = await sign_up_asha(session, email="ravi@example.com")
    ids = dict((await session.execute(select(Customer.email, Customer.id))).all())

    assert await find_customer_id(session, asha_token) == ids["asha@example.com"]
    assert await find_customer_id(session, ravi_token) == ids["ravi@example.com"]


async def test_log_in_ignores_capitals_in_the_email(session: AsyncSession) -> None:
    signup_token = await sign_up_asha(session)

    login_token = await log_in(session, "ASHA@example.com", PASSWORD)

    signup_customer = await find_customer_id(session, signup_token)
    assert signup_customer is not None
    assert await find_customer_id(session, login_token) == signup_customer


@pytest.mark.parametrize(
    ("email", "password"),
    [("ravi@example.com", PASSWORD), ("asha@example.com", "wrong password")],
)
async def test_wrong_email_and_wrong_password_raise_the_same_error(
    session: AsyncSession, email: str, password: str
) -> None:
    await sign_up_asha(session)

    with pytest.raises(LoginFailedError):
        await log_in(session, email, password)


async def test_customer_without_a_password_cannot_log_in(session: AsyncSession) -> None:
    session.add(Customer(email="eval@example.com"))
    await session.commit()

    with pytest.raises(LoginFailedError):
        await log_in(session, "eval@example.com", "")


async def test_each_login_gives_a_token_that_logs_out_alone(session: AsyncSession) -> None:
    await sign_up_asha(session)
    website_token = await log_in(session, "asha@example.com", PASSWORD)
    client_token = await log_in(session, "asha@example.com", PASSWORD)
    assert website_token != client_token

    await log_out(session, website_token)

    assert await find_customer_id(session, website_token) is None
    assert await find_customer_id(session, client_token) is not None


async def test_unknown_token_finds_nobody(session: AsyncSession) -> None:
    await sign_up_asha(session)

    assert await find_customer_id(session, "made-up") is None


@pytest.mark.parametrize(
    ("expires_at", "works"),
    [
        (datetime.now(UTC) - timedelta(seconds=1), False),
        (None, True),  # an Eval Token never expires
    ],
)
async def test_expiry_decides_whether_a_token_works(
    session: AsyncSession, expires_at: datetime | None, works: bool
) -> None:
    customer = Customer()
    session.add(customer)
    await session.flush()
    session.add(
        BearerToken(
            token_hash=hash_token("a-token"), customer_id=customer.id, expires_at=expires_at
        )
    )
    await session.commit()

    found = await find_customer_id(session, "a-token")

    assert found == (customer.id if works else None)
