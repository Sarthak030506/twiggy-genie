import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Address, Customer, Profile


def add_customer_with_address(session: Session) -> tuple[Customer, Address]:
    customer = Customer()
    session.add(customer)
    session.flush()  # the Customer row must exist before the Address points to it
    address = Address(
        customer_id=customer.id, city="Bengaluru", text="12 MG Road", lat=12.975, lng=77.606
    )
    session.add(address)
    session.flush()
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


def test_many_customers_can_have_no_email(session: Session) -> None:
    session.add_all([Customer(), Customer()])
    session.flush()

    without_email = select(func.count()).select_from(Customer).where(Customer.email.is_(None))
    assert session.scalar(without_email) == 2


def test_repeated_email_is_refused(session: Session) -> None:
    session.add_all([Customer(email="a@example.com"), Customer(email="a@example.com")])

    with pytest.raises(IntegrityError, match="uq_customers_email"):
        session.flush()


def test_blank_budget_is_accepted(session: Session) -> None:
    customer, address = add_customer_with_address(session)
    session.add(make_profile(customer, address, budget=None))
    session.flush()
    session.expire_all()

    profile = session.get_one(Profile, customer.id)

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
def test_profile_with_bad_value_is_refused(
    session: Session, changes: dict, constraint: str
) -> None:
    customer, address = add_customer_with_address(session)
    session.add(make_profile(customer, address, **changes))

    with pytest.raises(IntegrityError, match=constraint):
        session.flush()
