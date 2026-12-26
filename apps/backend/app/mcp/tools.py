"""The MCP Tools. Each one calls a service, which holds all the rules.

The docstring of a Tool is its description, written for a model that has never seen this project.
"""

from typing import Annotated

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, ValidationError

from app.api.schemas.auth import Text
from app.mcp.refusals import allow_refusal, show_refusals
from app.mcp.server import get_caller_id, mcp, open_session
from app.services import cart, catalogue, orders
from app.services.cart import MAX_QUANTITY, CartView
from app.services.catalogue import (
    RestaurantView,
    SearchFilters,
    SearchResult,
    SearchText,
    Spice,
)
from app.services.orders import OrderPreviewView, OrderView

# strict refuses other types. Without it, false would be read as 0 and remove the Dish.
Quantity = Annotated[int, Field(strict=True, ge=0, le=MAX_QUANTITY)]
Flag = Annotated[bool, Field(strict=True)]  # only a real true, and not "yes" or 1

# Hints that help an MCP Client decide when to ask a person. They protect nothing by themselves. A
# Tool without one counts as possibly destructive, which is right for place_order.
READ_ONLY = ToolAnnotations(read_only_hint=True)
DESTRUCTIVE = ToolAnnotations(destructive_hint=True)


class TrackResult(BaseModel):
    orders: list[OrderView]  # newest first


# One argument for each field of SearchFilters, with the same limits. A test keeps the two equal.
@mcp.tool(annotations=READ_ONLY)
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


@mcp.tool(annotations=READ_ONLY)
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


@mcp.tool(annotations=READ_ONLY)
@show_refusals
async def view_cart() -> CartView:
    """Show the Customer's Cart: its Dishes, their quantities, the total in rupees and the ETA.

    A Dish with a reason_code can no longer be ordered. Remove it before the Order Preview.
    """
    async with open_session() as session:
        return await cart.view_cart(session, get_caller_id())


@mcp.tool()
@show_refusals
async def preview_order() -> OrderPreviewView:
    """Prepare an Order from the Cart. Nothing is ordered yet. The Cart must not be empty.

    Show the Customer the Dishes, address, total, ETA and any warnings, and ask for a clear yes.
    Only then call place_order with the confirmation_id, which works once and for 10 minutes. If the
    Cart or the Profile changes, preview again. The address comes from the Profile and cannot be
    changed here.
    """
    async with open_session() as session:
        return await orders.preview_order(session, get_caller_id())


@mcp.tool()
@show_refusals
async def place_order(confirmation_id: str, acknowledge_high_value: Flag = False) -> OrderView:
    """Place the Order. Call this only after the Customer saw the Order Preview and said yes.

    confirmation_id comes from preview_order. If the preview has needs_high_value_acknowledgement,
    the total is above Rs 2,000: ask the Customer a second time about the amount, and send
    acknowledge_high_value as true only if they agree again. Never send it without asking.

    If this fails without a reason_code, the Order may still have been placed. Call it again with
    the same confirmation_id, which can never order twice: CONFIRMATION_USED means it was placed.
    """
    async with open_session() as session:
        return await orders.place_order(
            session, get_caller_id(), confirmation_id, acknowledge_high_value
        )


@mcp.tool(annotations=READ_ONLY)
@show_refusals
async def track_order(order_id: str | None = None) -> TrackResult:
    """Show where the Customer's Orders are. Always returns a list, orders, newest first.

    Without order_id, it holds every Order on the way, or only the latest Order if none is. If it
    holds more than one, ask the Customer which one they mean. An empty list means that they have
    never ordered. status is PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED or CANCELLED.
    """
    async with open_session() as session:
        return TrackResult(orders=await orders.track_orders(session, get_caller_id(), order_id))


@mcp.tool(annotations=DESTRUCTIVE)
@show_refusals
async def cancel_order(order_id: str) -> OrderView:
    """Cancel an Order. This cannot be undone, so be sure which Order the Customer means.

    It works only while the status is PLACED or ACCEPTED, before the Restaurant starts cooking. Get
    the order_id from track_order if you do not have it.
    """
    async with open_session() as session:
        return await orders.cancel_order(session, get_caller_id(), order_id)


# Last, so that it reaches all eight Tools. The SDK writes a schema for the successful result only.
for tool in mcp._tool_manager.list_tools():
    tool.fn_metadata.output_schema = allow_refusal(tool.fn_metadata.output_schema)
