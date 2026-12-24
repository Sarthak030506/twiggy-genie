"""The menu, Cart and search Tools, and the shape of a refusal, through real requests to /mcp."""

import json

import pytest
from httpx import AsyncClient

from app.services.guardrails import MESSAGES
from tests.test_auth_routes import sign_up
from tests.test_cart_routes import EMPTY
from tests.test_mcp_server import call_tool

# sign_up() makes a veg Customer with a peanut Allergen, in Indiranagar, Bengaluru.


def assert_refusal(result: dict, reason_code: str, message: str) -> None:
    """The refusal must have the shape in docs/design/mcp-server.md, section 2."""
    assert result["isError"] is True
    assert result["structuredContent"] == {"reason_code": reason_code, "message": message}
    [text] = result["content"]
    assert json.loads(text["text"]) == result["structuredContent"]


def assert_mistake(result: dict) -> str:
    """A mistake in the call is an error with no Reason Code. Returns its text."""
    assert result["isError"] is True
    assert "structuredContent" not in result
    [text] = result["content"]
    return text["text"]


def quantities(cart: dict) -> dict[str, int]:
    return {item["dish_id"]: item["quantity"] for item in cart["items"]}


async def view_cart(client: AsyncClient, headers: dict) -> dict:
    return (await call_tool(client, headers, "view_cart"))["structuredContent"]


async def test_the_menu_shows_every_dish_with_its_reason_code(
    mcp_client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)

    result = await call_tool(mcp_client, headers, "get_menu", restaurant_id="R001")

    assert result["isError"] is False
    menu = result["structuredContent"]
    assert menu["name"] == "Chaat Hub 1"
    reason_codes = {dish["id"]: dish["reason_code"] for dish in menu["dishes"]}
    assert len(reason_codes) == 25
    assert reason_codes["D0001"] is None
    assert reason_codes["D0002"] == "DIET_BLOCKED"
    assert reason_codes["D0010"] == "ALLERGEN_BLOCKED"


async def test_quantity_is_one_if_not_sent_and_is_the_final_number(
    mcp_client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)

    async def add(**arguments) -> dict:
        result = await call_tool(mcp_client, headers, "add_to_cart", dish_id="D0001", **arguments)
        assert result["isError"] is False
        assert result["structuredContent"] == await view_cart(mcp_client, headers)
        return result["structuredContent"]

    assert quantities(await add()) == {"D0001": 1}
    assert quantities(await add(quantity=2)) == {"D0001": 2}
    assert quantities(await add(quantity=2)) == {"D0001": 2}
    assert await add(quantity=0) == EMPTY


@pytest.mark.parametrize(
    ("reason_code", "dish_id", "changes"),
    [
        ("ALLERGEN_BLOCKED", "D0010", {}),
        ("DIET_BLOCKED", "D0002", {}),
        ("RESTAURANT_CLOSED", "D0301", {"allergens": []}),  # from R013
        ("OUTSIDE_CITY", "D0251", {}),  # from R011, in Pune
        ("DIFFERENT_RESTAURANT", "D0153", {}),  # from R007
    ],
)
async def test_a_refused_dish_gives_its_reason_code_and_changes_nothing(
    mcp_client: AsyncClient, seed_restaurants, reason_code: str, dish_id: str, changes: dict
) -> None:
    await seed_restaurants("R001", "R007", "R011", "R013")
    headers = await sign_up(mcp_client, **changes)
    await call_tool(mcp_client, headers, "add_to_cart", dish_id="D0001", quantity=2)
    before = await view_cart(mcp_client, headers)

    result = await call_tool(mcp_client, headers, "add_to_cart", dish_id=dish_id)

    assert_refusal(result, reason_code, MESSAGES[reason_code])
    assert await view_cart(mcp_client, headers) == before


async def test_replace_cart_empties_the_cart_first(
    mcp_client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001", "R007")
    headers = await sign_up(mcp_client)
    await call_tool(mcp_client, headers, "add_to_cart", dish_id="D0001")

    result = await call_tool(mcp_client, headers, "add_to_cart", dish_id="D0153", replace_cart=True)

    assert quantities(result["structuredContent"]) == {"D0153": 1}


async def test_an_unknown_id_is_refused(mcp_client: AsyncClient) -> None:
    headers = await sign_up(mcp_client)

    menu = await call_tool(mcp_client, headers, "get_menu", restaurant_id="R999")
    assert_refusal(menu, "UNKNOWN_RESTAURANT", "There is no Restaurant R999")
    added = await call_tool(mcp_client, headers, "add_to_cart", dish_id="D9999")
    assert_refusal(added, "UNKNOWN_DISH", "There is no Dish D9999")


async def test_an_extra_argument_is_ignored(mcp_client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)

    result = await call_tool(
        mcp_client, headers, "add_to_cart", dish_id="D0001", restaurant_id="R001"
    )

    assert quantities(result["structuredContent"]) == {"D0001": 1}


@pytest.mark.parametrize(
    "changes",
    [
        {"quantity": False},
        {"quantity": -1},
        {"quantity": 51},
        {"replace_cart": "yes"},
        {"dish_id": "D0001\x00"},
    ],
)
async def test_a_bad_value_is_an_error_without_a_reason_code(
    mcp_client: AsyncClient, seed_restaurants, changes: dict
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(mcp_client)
    await call_tool(mcp_client, headers, "add_to_cart", dish_id="D0001", quantity=2)
    before = await view_cart(mcp_client, headers)

    result = await call_tool(mcp_client, headers, "add_to_cart", **{"dish_id": "D0001", **changes})

    [name] = changes
    assert name in assert_mistake(result)
    assert await view_cart(mcp_client, headers) == before


async def test_a_restaurant_id_with_a_nul_character_is_an_error(mcp_client: AsyncClient) -> None:
    headers = await sign_up(mcp_client)

    result = await call_tool(mcp_client, headers, "get_menu", restaurant_id="R001\x00")

    assert "restaurant_id" in assert_mistake(result)


async def test_a_crash_tells_the_caller_nothing(
    mcp_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = await sign_up(mcp_client)

    async def crash(*args) -> None:
        raise RuntimeError("a detail that must stay on the server")

    monkeypatch.setattr("app.services.cart.view_cart", crash)

    result = await call_tool(mcp_client, headers, "view_cart")

    assert assert_mistake(result) == "Error executing tool view_cart"
