"""A Customer and what belongs to them: Addresses, one Profile and Bearer Tokens."""

import uuid
from datetime import datetime

from sqlalchemy import ARRAY, CheckConstraint, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.catalogue import ALLERGENS_CHECK

DIETS = ("veg", "eggetarian", "jain", "nonveg")


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Both blank for an Eval Token Customer. Postgres allows many blank values in a unique column.
    email: Mapped[str | None] = mapped_column(unique=True)
    password_hash: Mapped[str | None]


class Address(Base):
    """Never edited: a new Address is a new row, so past Orders keep the one they went to."""

    __tablename__ = "addresses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"))
    city: Mapped[str]
    text: Mapped[str]
    lat: Mapped[float]
    lng: Mapped[float]


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint(f"diet IN {DIETS}", name="diet"),
        CheckConstraint(ALLERGENS_CHECK, name="allergens"),
        CheckConstraint("budget >= 0", name="budget"),  # a blank Budget passes
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), primary_key=True)
    address_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("addresses.id"))  # the current one
    diet: Mapped[str]
    allergens: Mapped[list[str]] = mapped_column(ARRAY(Text))
    budget: Mapped[int | None]  # whole rupees


class BearerToken(Base):
    __tablename__ = "bearer_tokens"

    token_hash: Mapped[str] = mapped_column(primary_key=True)  # SHA-256; the token is never stored
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"))
    expires_at: Mapped[datetime | None]
