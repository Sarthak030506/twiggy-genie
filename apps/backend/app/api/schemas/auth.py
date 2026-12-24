"""Request and response shapes for signup and login."""

from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.models.catalogue import ALLERGENS
from app.models.customer import DIETS

# Literal reads a tuple as its separate values, so these allow exactly what the database allows.
Diet = Literal[DIETS]
Allergen = Literal[ALLERGENS]

Budget = Annotated[int, Field(ge=0, le=2_147_483_647)]  # the largest number the column can hold
# Spaces at the ends are removed first. The pattern refuses \x00, which Postgres cannot store.
Text = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[^\x00]*$")]

# extra="forbid" refuses unknown fields. Without it, a misspelt field would be silently ignored.


class AddressIn(BaseModel, extra="forbid"):
    city: str  # must be one of our six
    area: Text = Field(min_length=1)  # any neighbourhood, not only the preset Areas
    street: Text = Field(min_length=1)  # flat and street, typed by the Customer


class SignupIn(BaseModel, extra="forbid"):
    email: EmailStr
    password: str = Field(min_length=8)
    address: AddressIn
    diet: Diet
    allergens: list[Allergen]  # no default, so "no allergies" must be said with []
    budget: Budget | None = None


class LoginIn(BaseModel, extra="forbid"):
    email: Text  # EmailStr trims spaces at signup, so login must too
    password: str


# Unlike the others, this ignores unknown fields. The organisers write the request, so an extra
# field must not fail their tests.
class EvalTokenIn(BaseModel):
    diet: Diet
    allergens: list[Allergen]  # no default, so a misspelt field cannot mean "no allergies"
    city: str  # must be one of our six
    budget: Budget | None = None


class TokenOut(BaseModel):
    token: str
