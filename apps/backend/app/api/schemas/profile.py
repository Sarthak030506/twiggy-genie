"""Request and response shapes for the Profile."""

from pydantic import BaseModel, Field

from app.api.schemas.auth import AddressIn, Allergen, Diet


class ProfileUpdateIn(BaseModel, extra="forbid"):
    """Every field may be left out. Only Budget may be null, which clears it."""

    # Pydantic does not check defaults. So None here means "not sent", while a null that was sent is
    # checked against the type and refused.
    address: AddressIn = None
    diet: Diet = None
    allergens: list[Allergen] = None
    budget: int | None = Field(default=None, ge=0)


class AddressOut(BaseModel, from_attributes=True):  # can be built from an Address row
    city: str
    text: str
    lat: float
    lng: float


class ProfileOut(BaseModel):
    address: AddressOut
    diet: Diet
    allergens: list[Allergen]
    budget: int | None
