"""Signup, login, logout, and finding which Customer a Bearer Token belongs to."""

import asyncio
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Address, BearerToken, Customer, Profile
from app.services.areas import CITY_CENTRES, find_city, find_coordinates

TOKEN_LIFETIME = timedelta(days=30)

password_hasher = PasswordHasher()


class EmailTakenError(Exception):
    """Another Customer already uses this email."""


class LoginFailedError(Exception):
    """The email or the password is wrong. It does not say which."""


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def add_bearer_token(
    session: AsyncSession, customer_id: uuid.UUID, lifetime: timedelta | None
) -> str:
    """Returns the token itself. Only its hash is saved, so it cannot be shown again."""
    token = secrets.token_urlsafe(32)
    session.add(
        BearerToken(
            token_hash=hash_token(token),
            customer_id=customer_id,
            expires_at=datetime.now(UTC) + lifetime if lifetime else None,  # None: never expires
        )
    )
    return token


def build_address(customer_id: uuid.UUID, city: str, area: str, street: str) -> Address:
    city = find_city(city)  # saved in our spelling, the one the Restaurants use
    lat, lng = find_coordinates(city, area)
    return Address(customer_id=customer_id, city=city, text=f"{street}, {area}", lat=lat, lng=lng)


async def save_new_customer(
    session: AsyncSession,
    address: Address,
    *,
    diet: str,
    allergens: list[str],
    budget: int | None,
    token_lifetime: timedelta | None,
) -> str:
    """Adds the Address, Profile and Bearer Token of a Customer who was just flushed, then commits
    all four rows together. Returns the token."""
    session.add(address)
    await session.flush()  # the Address row must exist before the Profile points to it

    session.add(
        Profile(
            customer_id=address.customer_id,
            address_id=address.id,
            diet=diet,
            allergens=allergens,
            budget=budget,
        )
    )
    token = add_bearer_token(session, address.customer_id, token_lifetime)
    await session.commit()
    return token


async def sign_up(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    city: str,
    area: str,
    street: str,
    diet: str,
    allergens: list[str],
    budget: int | None,
) -> str:
    """Saves the Customer, Address, Profile and Bearer Token together, and returns the token."""
    # argon2 is slow on purpose. In a thread, it does not stop other requests while it runs.
    password_hash = await asyncio.to_thread(password_hasher.hash, password)

    # The flush sends the row to Postgres, because the Address points to it. Nothing is kept until
    # the commit in save_new_customer.
    customer = Customer(email=email.lower(), password_hash=password_hash)
    session.add(customer)
    try:
        await session.flush()
    except IntegrityError as error:  # the only rule this row can break is the unique email
        await session.rollback()
        raise EmailTakenError from error

    return await save_new_customer(
        session,
        build_address(customer.id, city, area, street),
        diet=diet,
        allergens=allergens,
        budget=budget,
        token_lifetime=TOKEN_LIFETIME,
    )


async def create_eval_customer(
    session: AsyncSession, *, city: str, diet: str, allergens: list[str], budget: int | None
) -> str:
    """Saves a Customer who has only a city, and returns their Eval Token, which never expires."""
    city = find_city(city)
    lat, lng = CITY_CENTRES[city]

    customer = Customer()  # no email and no password, so nobody can log in as this Customer
    session.add(customer)
    await session.flush()

    return await save_new_customer(
        session,
        Address(customer_id=customer.id, city=city, text="City centre", lat=lat, lng=lng),
        diet=diet,
        allergens=allergens,
        budget=budget,
        token_lifetime=None,
    )


async def log_in(session: AsyncSession, email: str, password: str) -> str:
    """Returns a new Bearer Token. The Customer's other tokens keep working."""
    customer = await session.scalar(select(Customer).where(Customer.email == email.lower()))
    if customer is None or customer.password_hash is None:
        raise LoginFailedError
    try:
        await asyncio.to_thread(password_hasher.verify, customer.password_hash, password)
    except VerifyMismatchError:
        raise LoginFailedError from None

    token = add_bearer_token(session, customer.id, TOKEN_LIFETIME)
    await session.commit()
    return token


async def log_out(session: AsyncSession, token: str) -> None:
    await session.execute(delete(BearerToken).where(BearerToken.token_hash == hash_token(token)))
    await session.commit()


async def find_customer_id(session: AsyncSession, token: str) -> uuid.UUID | None:
    """The Customer this Bearer Token belongs to, or None if it is unknown or expired."""
    not_expired = or_(
        BearerToken.expires_at.is_(None),  # blank means it never expires
        BearerToken.expires_at > datetime.now(UTC),
    )
    return await session.scalar(
        select(BearerToken.customer_id).where(
            BearerToken.token_hash == hash_token(token), not_expired
        )
    )
