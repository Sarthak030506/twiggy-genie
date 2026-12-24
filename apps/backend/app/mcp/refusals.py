"""Turns a service's refusal into an MCP error result that carries its Reason Code."""

import json
import uuid
from collections.abc import Awaitable, Callable
from functools import wraps

from mcp.types import CallToolResult, TextContent

from app.api.schemas.orders import OrderRefusalOut
from app.services.cart import UnknownDishError
from app.services.catalogue import UnknownRestaurantError
from app.services.guardrails import RefusedError
from app.services.orders import UnknownOrderError

# REST answers these with a 404, which a Tool does not have.
UNKNOWN_CODES = {
    UnknownRestaurantError: "UNKNOWN_RESTAURANT",
    UnknownDishError: "UNKNOWN_DISH",
    UnknownOrderError: "UNKNOWN_ORDER",
}


def refusal_result(
    reason_code: str, message: str, order_id: uuid.UUID | None = None
) -> CallToolResult:
    refusal = OrderRefusalOut(reason_code=reason_code, message=message, order_id=order_id)
    # mode="json" turns the uuid into text. exclude_none leaves out an order_id that is not set.
    fields = refusal.model_dump(mode="json", exclude_none=True)
    # The text is for MCP Clients that show the model only text.
    text = TextContent(type="text", text=json.dumps(fields))
    return CallToolResult(is_error=True, structured_content=fields, content=[text])


def allow_refusal(output_schema: dict) -> dict:
    """A Tool's output schema, changed to describe a refusal as well as a successful result.

    Some MCP Clients compare a refusal with this schema too. If it did not fit, they would show an
    error about the schema, and the Reason Code would be lost.
    """
    success = dict(output_schema)
    shared = success.pop("$defs", {})  # references to these start from the top of the schema
    refusal = OrderRefusalOut.model_json_schema()
    return {"type": "object", "anyOf": [success, refusal], "$defs": shared}


def show_refusals(tool: Callable[..., Awaitable]) -> Callable[..., Awaitable]:
    """A decorator for every Tool. Without it, a refusal would look like a crash to the caller."""

    @wraps(tool)  # keeps the Tool's name, arguments and description, which the SDK publishes
    async def call(**arguments):
        try:
            return await tool(**arguments)
        except RefusedError as error:
            return refusal_result(error.reason_code, error.message, error.order_id)
        except tuple(UNKNOWN_CODES) as error:
            return refusal_result(UNKNOWN_CODES[type(error)], str(error))

    return call
