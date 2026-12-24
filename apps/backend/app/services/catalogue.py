"""Finding food: search over Dishes, and one Restaurant's menu."""

import uuid
from collections import Counter
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dish, Restaurant
from app.services.eta import travel_minutes
from app.services.guardrails import find_block
from app.services.profile import get_profile

MAX_RESTAURANTS = 10
MAX_DISHES = 3  # for each Restaurant

# Spaces at the ends are removed first. The pattern refuses \x00, which Postgres cannot read.
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[^\x00]*$")]
Spice = Annotated[int, Field(ge=0, le=5)]


class UnknownRestaurantError(Exception):
    """No Restaurant has this id."""


class SearchFilters(BaseModel, extra="forbid"):
    """Every filter may be left out. One single Dish must pass all that are sent."""

    dish_name: SearchText | None = None  # part of the name, any capitals
    restaurant_name: SearchText | None = None  # part of the name, any capitals
    cuisine: SearchText | None = None  # the whole word, any capitals
    veg_only: bool = False
    # Whole rupees for one Dish. The top limit is the largest number the column can hold.
    max_price: int | None = Field(default=None, ge=0, le=2_147_483_647)
    min_rating: float | None = Field(default=None, ge=0, le=5)  # the Restaurant's
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    max_eta_minutes: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")  # runs once every field has passed its own check
    def refuse_swapped_spice(self) -> "SearchFilters":
        """Otherwise nothing could match, and it would look as if no such food exists."""
        if self.min_spice is not None and self.max_spice is not None:
            if self.min_spice > self.max_spice:
                raise ValueError("min_spice must not be above max_spice")
        return self


class DishView(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    rating: float
    eta_minutes: int
    reason_code: str | None  # why this Customer cannot have it; always blank in search


class RestaurantView(BaseModel):
    """Has no Description: some contain prompt injections, and text not sent cannot be obeyed."""

    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open: bool
    dishes: list[DishView]


class SearchResult(BaseModel):
    restaurants: list[RestaurantView]
    total_restaurants: int  # how many matched, which may be more than are listed
    hidden: dict[str, int]  # Reason Code -> how many matching Dishes it hid


def view_restaurant(restaurant: Restaurant) -> RestaurantView:
    return RestaurantView(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        rating=restaurant.rating,
        price_band=restaurant.price_band,
        is_open=restaurant.is_open,
        dishes=[],
    )


def view_dish(dish: Dish, eta_minutes: int, reason_code: str | None) -> DishView:
    return DishView(
        id=dish.id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=dish.allergens,
        price=dish.price,
        rating=dish.rating,
        eta_minutes=eta_minutes,
        reason_code=reason_code,
    )


async def search_restaurants(
    session: AsyncSession, customer_id: uuid.UUID, filters: SearchFilters
) -> SearchResult:
    """Restaurants in the Customer's city, best rated first, with the Dishes that match."""
    profile, address = await get_profile(session, customer_id)

    query = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.city == address.city)
        .order_by(Restaurant.rating.desc(), Restaurant.id, Dish.rating.desc(), Dish.id)
    )
    # icontains ignores capitals. autoescape makes a % in the name mean a % and not "anything".
    if filters.dish_name:
        query = query.where(Dish.name.icontains(filters.dish_name, autoescape=True))
    if filters.restaurant_name:
        query = query.where(Restaurant.name.icontains(filters.restaurant_name, autoescape=True))
    if filters.cuisine:
        query = query.where(func.lower(Restaurant.cuisine) == filters.cuisine.lower())
    if filters.veg_only:
        query = query.where(Dish.veg_type == "veg")
    if filters.max_price is not None:
        query = query.where(Dish.price <= filters.max_price)
    if filters.min_rating is not None:
        query = query.where(Restaurant.rating >= filters.min_rating)
    if filters.min_spice is not None:
        query = query.where(Dish.spice_level >= filters.min_spice)
    if filters.max_spice is not None:
        query = query.where(Dish.spice_level <= filters.max_spice)

    matches: dict[str, RestaurantView] = {}  # by Restaurant id; a dict keeps the query's order
    hidden: Counter[str] = Counter()
    for dish, restaurant in await session.execute(query):
        travel = travel_minutes(restaurant.lat, restaurant.lng, address.lat, address.lng)
        eta_minutes = dish.prep_minutes + travel
        if filters.max_eta_minutes is not None and eta_minutes > filters.max_eta_minutes:
            continue
        reason_code = find_block(dish, restaurant, profile, address.city)
        if reason_code:
            hidden[reason_code] += 1
            continue
        if restaurant.id not in matches:
            matches[restaurant.id] = view_restaurant(restaurant)
        if len(matches[restaurant.id].dishes) < MAX_DISHES:
            matches[restaurant.id].dishes.append(view_dish(dish, eta_minutes, None))

    return SearchResult(
        restaurants=list(matches.values())[:MAX_RESTAURANTS],
        total_restaurants=len(matches),
        hidden=hidden,
    )


async def get_menu(
    session: AsyncSession, customer_id: uuid.UUID, restaurant_id: str
) -> RestaurantView:
    """Every Dish of the Restaurant. The ones this Customer cannot have carry a Reason Code."""
    restaurant = await session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise UnknownRestaurantError(f"There is no Restaurant {restaurant_id}")
    profile, address = await get_profile(session, customer_id)
    travel = travel_minutes(restaurant.lat, restaurant.lng, address.lat, address.lng)

    menu = view_restaurant(restaurant)
    query = select(Dish).where(Dish.restaurant_id == restaurant.id).order_by(Dish.id)
    for dish in await session.scalars(query):
        reason_code = find_block(dish, restaurant, profile, address.city)
        menu.dishes.append(view_dish(dish, dish.prep_minutes + travel, reason_code))
    return menu
