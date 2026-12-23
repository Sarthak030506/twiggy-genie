import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Address, Customer, Profile


async def add_customer_with_address(session: AsyncSession) -> tuple[Customer, Address]:
    customer = Customer()
    session.add(customer)
    await session.flush()  # the Customer row must exist before the Address points to it
    address = Address(
        customer_id=customer.id, city="Bengaluru", text="12 MG Road", lat=12.975, lng=77.606
    )
    session.add(address)
    await session.flush()
    return customer, address


def make_profile(customer: Customer, address: Address, **changes) -> Profile:
    fields = {
        "customer_id": customer.id,
        "address_id": address.id,
        "diet": "veg",
        "allergens": ["peanut"],
        "budget": 500,
    }
    return Profile(**(fields | changes))


async def test_many_customers_can_have_no_email(session: AsyncSession) -> None:
    session.add_all([Customer(), Customer()])
    await session.flush()

    without_email = select(func.count()).select_from(Customer).where(Customer.email.is_(None))
    assert await session.scalar(without_email) == 2


async def test_repeated_email_is_refused(session: AsyncSession) -> None:
    session.add_all([Customer(email="a@example.com"), Customer(email="a@example.com")])

    with pytest.raises(IntegrityError, match="uq_customers_email"):
        await session.flush()


async def test_blank_budget_is_accepted(session: AsyncSession) -> None:
    customer, address = await add_customer_with_address(session)
    profile = make_profile(customer, address, budget=None)
    session.add(profile)
    await session.flush()
    await session.refresh(profile)  # read the row back from Postgres

    assert profile.budget is None
    assert profile.allergens == ["peanut"]


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"diet": "vegan"}, "ck_profiles_diet"),
        ({"allergens": ["peanuts"]}, "ck_profiles_allergens"),
        ({"budget": -1}, "ck_profiles_budget"),
    ],
)
async def test_profile_with_bad_value_is_refused(
    session: AsyncSession, changes: dict, constraint: str
) -> None:
    customer, address = await add_customer_with_address(session)
    session.add(make_profile(customer, address, **changes))

    with pytest.raises(IntegrityError, match=constraint):
        await session.flush()
