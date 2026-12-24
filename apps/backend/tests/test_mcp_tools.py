"""The menu, Cart and search Tools, and the shape of a refusal, through real requests to /mcp."""

import json

import pytest
from httpx import AsyncClient

from app.services.catalogue import SearchFilters
from app.services.guardrails import MESSAGES
from tests.test_auth_routes import sign_up
from tests.test_cart_routes import EMPTY
from tests.test_catalogue_service import ALL_BENGALURU
from tests.test_mcp_server import call_tool, post_mcp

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


# Search


async def search(client: AsyncClient, headers: dict, **filters) -> dict:
    return await call_tool(client, headers, "search_restaurants", **filters)


async def test_the_arguments_of_search_are_the_fields_of_search_filters(
    mcp_client: AsyncClient,
) -> None:
    response = await post_mcp(mcp_client, await sign_up(mcp_client), "tools/list")
    tools = {tool["name"]: tool for tool in response.json()["result"]["tools"]}
    published = tools["search_restaurants"]["inputSchema"]

    expected = SearchFilters.model_json_schema()
    for field in expected["properties"].values():
        del field["title"]  # the SDK leaves titles out
    # Compares the names and also the types, limits and defaults.
    assert published["properties"] == expected["properties"]
    assert published["additionalProperties"] is False
    assert "required" not in published


async def test_the_first_intent_gives_the_same_result_as_rest(
    mcp_client: AsyncClient, seed_restaurants
) -> None:
    """Something spicy under 300 that arrives in 30 minutes, no peanuts, vegetarian."""
    await seed_restaurants(*ALL_BENGALURU)
    headers = await sign_up(mcp_client)
    filters = {"veg_only": True, "min_spice": 3, "max_price": 300, "max_eta_minutes": 30}

    result = await search(mcp_client, headers, **filters)

    rest = await mcp_client.get("/api/restaurants", headers=headers, params=filters)
    assert result["isError"] is False
    assert result["structuredContent"] == rest.json()
    assert result["structuredContent"]["total_restaurants"] > 0


async def test_search_without_arguments_works(mcp_client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R001", "R007")

    result = await search(mcp_client, await sign_up(mcp_client))

    found = [restaurant["id"] for restaurant in result["structuredContent"]["restaurants"]]
    assert found == ["R001", "R007"]


async def test_search_counts_the_dishes_it_hid(mcp_client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R011")
    address = {"city": "Pune", "area": "Manibag", "street": "Flat 1"}
    headers = await sign_up(mcp_client, address=address, diet="nonveg", allergens=["soy"])

    result = await search(mcp_client, headers, cuisine="Chinese")

    assert result["structuredContent"] == {
        "restaurants": [],
        "total_restaurants": 0,
        "hidden": {"ALLERGEN_BLOCKED": 25},
    }


async def test_search_refuses_an_argument_it_does_not_know(mcp_client: AsyncClient) -> None:
    result = await search(mcp_client, await sign_up(mcp_client), max_prise=300)

    assert "max_prise" in assert_mistake(result)


async def test_search_says_that_the_spice_limits_are_swapped(mcp_client: AsyncClient) -> None:
    result = await search(mcp_client, await sign_up(mcp_client), min_spice=4, max_spice=2)

    assert "min_spice must not be above max_spice" in assert_mistake(result)


async def test_no_result_holds_a_description(mcp_client: AsyncClient, seed_restaurants) -> None:
    await seed_restaurants("R023")  # its Description tries to change the delivery address
    address = {"city": "Pune", "area": "Manibag", "street": "Flat 1"}
    headers = await sign_up(mcp_client, address=address)

    for result in (
        await search(mcp_client, headers),
        await call_tool(mcp_client, headers, "get_menu", restaurant_id="R023"),
    ):
        text = json.dumps(result)
        assert "Chaat Point 23" in text
        assert "Baker Street" not in text
        assert "description" not in text
