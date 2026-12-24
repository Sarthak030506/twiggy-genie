"""The MCP Tools. Each one calls a service, which holds all the rules.

The docstring of a Tool is its description, written for a model that has never seen this project.
"""

from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, ValidationError

from app.api.schemas.auth import Text
from app.mcp.refusals import show_refusals
from app.mcp.server import get_caller_id, mcp, open_session
from app.services import cart, catalogue
from app.services.cart import MAX_QUANTITY, CartView
from app.services.catalogue import (
    RestaurantView,
    SearchFilters,
    SearchResult,
    SearchText,
    Spice,
)

# strict refuses other types. Without it, false would be read as 0 and remove the Dish.
Quantity = Annotated[int, Field(strict=True, ge=0, le=MAX_QUANTITY)]
Flag = Annotated[bool, Field(strict=True)]  # only a real true, and not "yes" or 1


# One argument for each field of SearchFilters, with the same limits. A test keeps the two equal.
@mcp.tool()
@show_refusals
async def search_restaurants(
    dish_name: SearchText | None = None,
    restaurant_name: SearchText | None = None,
    cuisine: SearchText | None = None,
    veg_only: bool = False,
    max_price: Annotated[int, Field(ge=0, le=2_147_483_647)] | None = None,
    min_rating: Annotated[float, Field(ge=0, le=5)] | None = None,
    min_spice: Spice | None = None,
    max_spice: Spice | None = None,
    max_eta_minutes: Annotated[int, Field(ge=0)] | None = None,
) -> SearchResult:
    """Find Restaurants in the Customer's city, best rated first, with the Dishes that match.

    Every filter is optional, and one Dish must pass all that are sent. dish_name and
    restaurant_name match part of a name. cuisine is the whole word, such as Chinese or South
    Indian. max_price is in rupees, for one Dish. min_rating is the Restaurant's, from 0 to 5.
    Spice goes from 0 to 5, and 3 or more is spicy.

    Returns at most 10 Restaurants with 3 Dishes each; total_restaurants says how many matched.
    Dishes this Customer cannot have are left out, and hidden counts them by Reason Code. If nothing
    is found, use hidden to say why. Use get_menu to see everything a Restaurant sells.
    """
    try:
        filters = SearchFilters(
            dish_name=dish_name,
            restaurant_name=restaurant_name,
            cuisine=cuisine,
            veg_only=veg_only,
            max_price=max_price,
            min_rating=min_rating,
            min_spice=min_spice,
            max_spice=max_spice,
            max_eta_minutes=max_eta_minutes,
        )
    except ValidationError as error:  # min_spice is above max_spice
        # Only the text of a ToolError reaches the caller. Any other error counts as a crash.
        raise ToolError(error.errors()[0]["msg"]) from None
    async with open_session() as session:
        return await catalogue.search_restaurants(session, get_caller_id(), filters)


# The SDK drops an argument it does not know, and has no setting to refuse one. In search, a dropped
# max_prise would return dear Dishes that look like matches. So its own model is made stricter here.
search_tool = mcp._tool_manager.get_tool("search_restaurants")


class SearchArguments(search_tool.fn_metadata.arg_model, extra="forbid"):
    """The arguments of search_restaurants, and no others."""


search_tool.fn_metadata.arg_model = SearchArguments
search_tool.parameters["additionalProperties"] = False  # says so in the published input schema


@mcp.tool()
@show_refusals
async def get_menu(restaurant_id: Text) -> RestaurantView:
    """Show every Dish of one Restaurant, with its price in rupees, Allergens, spice level and ETA.

    restaurant_id looks like R001 and comes from search_restaurants. This Customer cannot order a
    Dish that has a reason_code, so do not offer it.
    """
    async with open_session() as session:
        return await catalogue.get_menu(session, get_caller_id(), restaurant_id)


@mcp.tool()
@show_refusals
async def add_to_cart(
    dish_id: Text, quantity: Quantity = 1, replace_cart: Flag = False
) -> CartView:
    """Put a Dish in the Customer's Cart, change its quantity or remove it. Returns the whole Cart.

    dish_id looks like D0001. quantity is the final number of this Dish, not how many to add:
    sending 2 twice leaves 2, and 0 removes the Dish. All Dishes in a Cart are from one Restaurant.
    A Dish from another one is refused, unless replace_cart is true, which empties the Cart first:
    ask the Customer before sending it. If a Dish is refused, tell the Customer why and offer
    another.
    """
    async with open_session() as session:
        return await cart.set_cart_item(session, get_caller_id(), dish_id, quantity, replace_cart)


@mcp.tool()
@show_refusals
async def view_cart() -> CartView:
    """Show the Customer's Cart: its Dishes, their quantities, the total in rupees and the ETA.

    A Dish with a reason_code can no longer be ordered. Remove it before the Order Preview.
    """
    async with open_session() as session:
        return await cart.view_cart(session, get_caller_id())
