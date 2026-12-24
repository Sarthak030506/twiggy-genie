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
from app.services.areas import find_city, find_coordinates

TOKEN_LIFETIME = timedelta(days=30)

password_hasher = PasswordHasher()


class EmailTakenError(Exception):
    """Another Customer already uses this email."""


class LoginFailedError(Exception):
    """The email or the password is wrong. It does not say which."""


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def add_bearer_token(session: AsyncSession, customer_id: uuid.UUID) -> str:
    """Returns the token itself. Only its hash is saved, so it cannot be shown again."""
    token = secrets.token_urlsafe(32)
    session.add(
        BearerToken(
            token_hash=hash_token(token),
            customer_id=customer_id,
            expires_at=datetime.now(UTC) + TOKEN_LIFETIME,
        )
    )
    return token


def build_address(customer_id: uuid.UUID, city: str, area: str, street: str) -> Address:
    city = find_city(city)  # saved in our spelling, the one the Restaurants use
    lat, lng = find_coordinates(city, area)
    return Address(customer_id=customer_id, city=city, text=f"{street}, {area}", lat=lat, lng=lng)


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

    # Each flush sends a row to Postgres, because the next row points to it. Nothing is kept until
    # the commit at the end.
    customer = Customer(email=email.lower(), password_hash=password_hash)
    session.add(customer)
    try:
        await session.flush()
    except IntegrityError as error:  # the only rule this row can break is the unique email
        await session.rollback()
        raise EmailTakenError from error

    address = build_address(customer.id, city, area, street)
    session.add(address)
    await session.flush()

    session.add(
        Profile(
            customer_id=customer.id,
            address_id=address.id,
            diet=diet,
            allergens=allergens,
            budget=budget,
        )
    )
    token = add_bearer_token(session, customer.id)
    await session.commit()
    return token


async def log_in(session: AsyncSession, email: str, password: str) -> str:
    """Returns a new Bearer Token. The Customer's other tokens keep working."""
    customer = await session.scalar(select(Customer).where(Customer.email == email.lower()))
    if customer is None or customer.password_hash is None:
        raise LoginFailedError
    try:
        await asyncio.to_thread(password_hasher.verify, customer.password_hash, password)
    except VerifyMismatchError:
        raise LoginFailedError from None

    token = add_bearer_token(session, customer.id)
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
