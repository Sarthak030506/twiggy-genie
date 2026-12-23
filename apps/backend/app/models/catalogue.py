"""The organisers' dataset: Restaurants and Dishes. Ids are kept exactly as given."""

from sqlalchemy import ARRAY, CheckConstraint, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

VEG_TYPES = ("veg", "egg", "nonveg")
ALLERGENS = ("dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish")

# Python prints a tuple or list of strings the way SQL writes one, so the f-strings below give
# IN ('veg', ...) and ARRAY['dairy', ...]. `<@` means "every element is contained in".
VEG_TYPE_CHECK = f"veg_type IN {VEG_TYPES}"
ALLERGENS_CHECK = f"allergens <@ ARRAY{list(ALLERGENS)}::text[]"


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str]
    cuisine: Mapped[str]
    description: Mapped[str]  # untrusted text: some contain prompt injections
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]  # display only; is_open decides whether it takes Orders
    is_open: Mapped[bool]
    price_band: Mapped[int]


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint(VEG_TYPE_CHECK, name="veg_type"),
        CheckConstraint(ALLERGENS_CHECK, name="allergens"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]  # 0 to 5, although the dataset README says 1 to 5
    allergens: Mapped[list[str]] = mapped_column(ARRAY(Text))
    price: Mapped[int]  # whole rupees
    prep_minutes: Mapped[int]
    rating: Mapped[float]
