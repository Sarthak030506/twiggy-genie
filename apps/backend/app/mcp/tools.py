"""The MCP Tools. Each one calls a service, which holds all the rules."""

from app.mcp.server import get_caller_id, mcp, open_session
from app.services import cart
from app.services.cart import CartView


@mcp.tool()
async def view_cart() -> CartView:
    """Show the Customer's Cart: its Dishes, their quantities, the total in rupees and the ETA.

    A Dish with a reason_code can no longer be ordered and must be removed before the Order Preview.
    """
    async with open_session() as session:
        return await cart.view_cart(session, get_caller_id())
