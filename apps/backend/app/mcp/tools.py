"""The MCP Tools. Each one calls a service, which holds all the rules.

The docstring of a Tool is its description, written for a model that has never seen this project.
"""

from typing import Annotated

from pydantic import Field

from app.api.schemas.auth import Text
from app.mcp.refusals import show_refusals
from app.mcp.server import get_caller_id, mcp, open_session
from app.services import cart, catalogue
from app.services.cart import MAX_QUANTITY, CartView
from app.services.catalogue import RestaurantView

# strict refuses other types. Without it, false would be read as 0 and remove the Dish.
Quantity = Annotated[int, Field(strict=True, ge=0, le=MAX_QUANTITY)]
Flag = Annotated[bool, Field(strict=True)]  # only a real true, and not "yes" or 1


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
