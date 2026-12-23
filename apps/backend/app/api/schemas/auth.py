"""Request and response shapes for signup and login."""

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.models.catalogue import ALLERGENS
from app.models.customer import DIETS

# Literal reads a tuple as its separate values, so these allow exactly what the database allows.
Diet = Literal[DIETS]
Allergen = Literal[ALLERGENS]

# extra="forbid" refuses unknown fields. Without it, a misspelt field would be silently ignored.


class AddressIn(BaseModel, extra="forbid"):
    city: str
    area: str  # must be one of that city's Areas
    street: str  # flat and street, typed by the Customer


class SignupIn(BaseModel, extra="forbid"):
    email: EmailStr
    password: str = Field(min_length=8)
    address: AddressIn
    diet: Diet
    allergens: list[Allergen]  # no default, so "no allergies" must be said with []
    budget: int | None = Field(default=None, ge=0)


class LoginIn(BaseModel, extra="forbid"):
    email: str
    password: str


class TokenOut(BaseModel):
    token: str
