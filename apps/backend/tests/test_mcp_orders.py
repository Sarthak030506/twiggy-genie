"""The Order Tools, and the list of all eight, through real requests to /mcp."""

import json
import uuid
from datetime import timedelta

import pytest
from httpx import AsyncClient
from jsonschema import ValidationError, validate
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Order
from app.services.guardrails import MESSAGES
from tests.test_auth_routes import sign_up
from tests.test_cart_routes import EMPTY
from tests.test_eval_token_routes import REQUEST
from tests.test_mcp_server import call_tool, post_mcp
from tests.test_mcp_tools import assert_mistake, assert_refusal, view_cart
from tests.test_orders_service import count, expire, set_price

# sign_up() makes a veg Customer with a peanut Allergen, in Indiranagar, Bengaluru.


async def succeed(client: AsyncClient, headers: dict, tool: str, **arguments) -> dict:
    """Calls a Tool that must not refuse. Returns its fields."""
    result = await call_tool(client, headers, tool, **arguments)
    assert result["isError"] is False, result
    return result["structuredContent"]


async def preview_dosa(client: AsyncClient, headers: dict) -> str:
    """Puts one Dosa in the Cart and returns a Confirmation ID for it. Needs R001."""
    await succeed(client, headers, "add_to_cart", dish_id="D0001")
    return (await succeed(client, headers, "preview_order"))["confirmation_id"]


async def order_dosa(client: AsyncClient, headers: dict) -> str:
    """Orders one Dosa and returns the Order's id. Needs R001."""
    confirmation_id = await preview_dosa(client, headers)
    placed = await succeed(client, headers, "place_order", confirmation_id=confirmation_id)
    return placed["order_id"]


async def test_from_an_eval_token_to_a_cancelled_order(
    mcp_client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    token = (await mcp_client.post("/api/eval/token", json=REQUEST)).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    found = await succeed(mcp_client, headers, "search_restaurants", dish_name="mysore masala")
    dish_id = found["restaurants"][0]["dishes"][0]["id"]
    cart = await succeed(mcp_client, headers, "add_to_cart", dish_id=dish_id, quantity=2)

    preview = await succeed(mcp_client, headers, "preview_order")
    assert preview["total"] == cart["total"]
    assert preview["address"] == "City centre, Bengaluru"

    order = await succeed(
        mcp_client, headers, "place_order", confirmation_id=preview["confirmation_id"]
    )
    assert order["status"] == "PLACED"
    for field in ("items", "address", "total", "eta_minutes", "restaurant_name"):
        assert order[field] == preview[field]
    assert await view_cart(mcp_client, headers) == EMPTY

    assert await succeed(mcp_client, headers, "track_order") == {"orders": [order]}
    cancelled = await succeed(mcp_client, headers, "cancel_order", order_id=order["order_id"])
    assert cancelled["status"] == "CANCELLED"
    assert await succeed(mcp_client, headers, "track_order") == {"orders": [cancelled]}


async def test_no_order_is_placed_without_a_valid_confirmation_id(
    mcp_client: AsyncClient, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)
    confirmation_id = await preview_dosa(mcp_client, headers)

    fake = await call_tool(mcp_client, headers, "place_order", confirmation_id="fake")
    assert_refusal(fake, "CONFIRMATION_INVALID", MESSAGES["CONFIRMATION_INVALID"])
    missing = await call_tool(mcp_client, headers, "place_order")
    assert "confirmation_id" in assert_mistake(missing)

    await expire(session, confirmation_id)
    expired = await call_tool(mcp_client, headers, "place_order", confirmation_id=confirmation_id)
    assert_refusal(expired, "CONFIRMATION_EXPIRED", MESSAGES["CONFIRMATION_EXPIRED"])

    assert await count(session, Order) == 0


async def test_a_second_use_is_refused_with_the_order_id(
    mcp_client: AsyncClient, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)
    confirmation_id = await preview_dosa(mcp_client, headers)
    order = await succeed(mcp_client, headers, "place_order", confirmation_id=confirmation_id)

    result = await call_tool(mcp_client, headers, "place_order", confirmation_id=confirmation_id)

    assert result["isError"] is True
    assert result["structuredContent"] == {
        "reason_code": "CONFIRMATION_USED",
        "message": MESSAGES["CONFIRMATION_USED"],
        "order_id": order["order_id"],
    }
    assert json.loads(result["content"][0]["text"]) == result["structuredContent"]
    assert await count(session, Order) == 1


async def test_above_2000_only_a_real_true_places_the_order(
    mcp_client: AsyncClient, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    await set_price(session, "D0001", 2001)
    headers = await sign_up(mcp_client)
    confirmation_id = await preview_dosa(mcp_client, headers)

    async def place(**arguments) -> dict:
        return await call_tool(
            mcp_client, headers, "place_order", confirmation_id=confirmation_id, **arguments
        )

    code = "HIGH_VALUE_NOT_ACKNOWLEDGED"
    assert_refusal(await place(), code, MESSAGES[code])
    assert "acknowledge_high_value" in assert_mistake(await place(acknowledge_high_value="yes"))
    assert await count(session, Order) == 0

    placed = await place(acknowledge_high_value=True)
    assert placed["structuredContent"]["total"] == 2001


async def test_an_address_sent_to_place_order_changes_nothing(
    mcp_client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)
    confirmation_id = await preview_dosa(mcp_client, headers)

    order = await succeed(
        mcp_client,
        headers,
        "place_order",
        confirmation_id=confirmation_id,
        address="221B Baker Street",
    )

    assert order["address"] == "Flat 4, 12th Main, Indiranagar, Bengaluru"


async def test_an_empty_cart_is_refused(mcp_client: AsyncClient) -> None:
    result = await call_tool(mcp_client, await sign_up(mcp_client), "preview_order")

    assert_refusal(result, "EMPTY_CART", MESSAGES["EMPTY_CART"])


async def test_a_late_cancel_is_refused(
    mcp_client: AsyncClient, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)
    order_id = await order_dosa(mcp_client, headers)
    order = await session.get_one(Order, uuid.UUID(order_id))
    order.placed_at -= timedelta(days=1)
    await session.commit()

    result = await call_tool(mcp_client, headers, "cancel_order", order_id=order_id)

    message = f"{MESSAGES['TOO_LATE_TO_CANCEL']} This one is DELIVERED."
    assert_refusal(result, "TOO_LATE_TO_CANCEL", message)


async def test_tracking_always_gives_a_list(mcp_client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)
    assert await succeed(mcp_client, headers, "track_order") == {"orders": []}

    first = await order_dosa(mcp_client, headers)
    second = await order_dosa(mcp_client, headers)

    async def tracked(**arguments) -> list[str]:
        result = await succeed(mcp_client, headers, "track_order", **arguments)
        return [order["order_id"] for order in result["orders"]]

    assert await tracked() == [second, first]
    assert await tracked(order_id=first) == [first]
    unknown = await call_tool(mcp_client, headers, "track_order", order_id="fake")
    assert_refusal(unknown, "UNKNOWN_ORDER", "There is no Order fake")


async def test_cancel_needs_an_order_id(mcp_client: AsyncClient) -> None:
    result = await call_tool(mcp_client, await sign_up(mcp_client), "cancel_order")

    assert "order_id" in assert_mistake(result)


async def test_one_customer_never_places_tracks_or_cancels_anothers_order(
    mcp_client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    asha = await sign_up(mcp_client)
    ravi = await sign_up(mcp_client, email="ravi@example.com")
    ashas_order = await order_dosa(mcp_client, asha)
    # Both have the same Cart now, so only the Customer differs.
    ashas_id = await preview_dosa(mcp_client, asha)
    await preview_dosa(mcp_client, ravi)

    placed = await call_tool(mcp_client, ravi, "place_order", confirmation_id=ashas_id)
    assert_refusal(placed, "CONFIRMATION_INVALID", MESSAGES["CONFIRMATION_INVALID"])
    for tool in ("track_order", "cancel_order"):
        result = await call_tool(mcp_client, ravi, tool, order_id=ashas_order)
        assert_refusal(result, "UNKNOWN_ORDER", f"There is no Order {ashas_order}")
    assert await succeed(mcp_client, ravi, "track_order") == {"orders": []}

    [order] = (await succeed(mcp_client, asha, "track_order"))["orders"]
    assert (order["order_id"], order["status"]) == (ashas_order, "PLACED")
    await succeed(mcp_client, asha, "place_order", confirmation_id=ashas_id)  # still works


@pytest.fixture
async def tools(mcp_client: AsyncClient) -> dict[str, dict]:
    """Every Tool that /mcp lists, by name."""
    response = await post_mcp(mcp_client, await sign_up(mcp_client), "tools/list")
    return {tool["name"]: tool for tool in response.json()["result"]["tools"]}


async def test_exactly_the_eight_tools_are_listed(tools: dict[str, dict]) -> None:
    # The organisers' tests call these names. They must never change.
    assert set(tools) == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    for tool in tools.values():
        assert tool["description"]
        assert tool["inputSchema"]["type"] == "object"
        assert tool["outputSchema"]["type"] == "object"


async def test_every_output_schema_allows_a_refusal_and_nothing_else(
    tools: dict[str, dict],
) -> None:
    refusal = {"reason_code": "EMPTY_CART", "message": "The Cart is empty. Add a Dish first."}
    for tool in tools.values():
        validate(refusal, tool["outputSchema"])
        with pytest.raises(ValidationError):
            validate({"message": "neither a result nor a refusal"}, tool["outputSchema"])


async def test_real_results_and_refusals_fit_the_published_schema(
    mcp_client: AsyncClient, seed_restaurants, tools: dict[str, dict]
) -> None:
    """Some MCP Clients check this for every result, and hide one that does not fit."""
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client, email="ravi@example.com")
    confirmation_id = await preview_dosa(mcp_client, headers)

    async def call_and_validate(tool: str, **arguments) -> dict:
        result = await call_tool(mcp_client, headers, tool, **arguments)
        validate(result["structuredContent"], tools[tool]["outputSchema"])
        return result

    assert (await call_and_validate("add_to_cart", dish_id="D0010"))["isError"] is True
    order = {"confirmation_id": confirmation_id}
    assert (await call_and_validate("place_order", **order))["isError"] is False
    assert (await call_and_validate("place_order", **order))["isError"] is True  # with an order_id
    assert (await call_and_validate("track_order"))["isError"] is False


async def test_no_tool_asks_for_a_customer_or_an_address(tools: dict[str, dict]) -> None:
    arguments = [name for tool in tools.values() for name in tool["inputSchema"]["properties"]]

    assert "dish_id" in arguments  # so an empty list cannot pass
    for name in arguments:
        assert not any(word in name.lower() for word in ("user", "customer", "address"))


async def test_the_marks_say_which_tools_only_read_and_which_destroy(
    tools: dict[str, dict],
) -> None:
    marks = {name: tool["annotations"] for name, tool in tools.items() if "annotations" in tool}

    read_only = {"readOnlyHint": True}
    assert marks == {
        "search_restaurants": read_only,
        "get_menu": read_only,
        "view_cart": read_only,
        "track_order": read_only,
        "cancel_order": {"destructiveHint": True},
    }
