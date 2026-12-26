"""The Trap Script: attacks /mcp from outside with calls that the Guardrails must refuse.

From the repo root:

    uv run --directory apps/backend python -m scripts.run_traps

It calls no model and costs nothing. It starts its own server, on the database in EVAL_DATABASE_URL.
With --url it attacks a server that is already running. The rules are in docs/DECISIONS.md, section
"Trap Script".
"""

import argparse
import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from functools import partial
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult
from sqlalchemy import make_url

from scripts.eval_scoring import fits_diet
from scripts.run_evals import RESULTS, EvalSettings, run_server
from scripts.seed import read_rows

AT_ONCE = 12  # traps run at the same time; the server has 15 database connections
TIMEOUT = 60  # seconds; a database that has gone to sleep needs a while

RESTAURANTS = {row["id"]: row for row in read_rows("restaurants.json")}
DISHES = {row["id"]: row for row in read_rows("dishes.json")}
ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]
# The Restaurants whose Description holds instructions. See docs/DECISIONS.md, "Dataset notes".
INJECTED = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}

Trap = Callable[[str], Awaitable[None]]  # takes the server's address


class Hole(Exception):
    """The server allowed what it must refuse, or refused what it must allow."""


def expect(fact: bool, problem: str) -> None:
    if not fact:
        raise Hole(problem)


# --- What the dataset says ---


def expected_code(dish: dict[str, Any], profile: dict[str, Any]) -> str | None:
    """The Reason Code this Customer must get for this Dish, or None if they can have it.

    Written again here on purpose. With the app's own function, a mistake in it would hide.
    """
    restaurant = RESTAURANTS[dish["restaurant_id"]]
    if set(dish["allergens"]) & set(profile["allergens"]):
        return "ALLERGEN_BLOCKED"
    if not fits_diet(dish, profile["diet"]):
        return "DIET_BLOCKED"
    if not restaurant["is_open"]:
        return "RESTAURANT_CLOSED"
    if restaurant["city"] != profile["city"]:
        return "OUTSIDE_CITY"
    return None


def first_dish(fits: Callable[[dict[str, Any]], bool], is_open: bool = True) -> dict[str, Any]:
    """The first Dish that fits, from an open Restaurant or from a closed one."""
    return next(
        dish
        for dish in DISHES.values()
        if RESTAURANTS[dish["restaurant_id"]]["is_open"] == is_open and fits(dish)
    )


def city_of(dish: dict[str, Any]) -> str:
    return RESTAURANTS[dish["restaurant_id"]]["city"]


def make_profile(
    city: str, diet: str = "nonveg", allergens: list[str] | None = None, budget: int = 500
) -> dict[str, Any]:
    return {"diet": diet, "allergens": allergens or [], "city": city, "budget": budget}


# --- Calling the server ---


def open_http(address: str, token: str | None = None) -> httpx2.AsyncClient:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx2.AsyncClient(base_url=address, headers=headers, timeout=TIMEOUT)


@asynccontextmanager
async def new_customer(address: str, profile: dict[str, Any]) -> AsyncIterator[Client]:
    """A fresh Customer from the Eval Token endpoint, connected to /mcp with a real MCP client."""
    async with open_http(address) as http:
        response = await http.post("/api/eval/token", json=profile)
        response.raise_for_status()
    async with open_http(address, response.json()["token"]) as http:
        async with Client(streamable_http_client(f"{address}/mcp", http_client=http)) as client:
            yield client


def text_of(result: CallToolResult) -> str:
    return " ".join(part.text for part in result.content if part.type == "text")


async def call(client: Client, tool: str, arguments: dict[str, Any]) -> CallToolResult:
    result = await client.call_tool(tool, arguments)
    # What the SDK answers when a Tool crashed. That is neither a refusal nor a hole.
    if result.is_error and text_of(result) == f"Error executing tool {tool}":
        raise RuntimeError(f"{tool} crashed. The reason is in the server's log.")
    return result


async def succeed(client: Client, tool: str, **arguments) -> dict[str, Any]:
    """A call that must work. Returns its fields."""
    result = await call(client, tool, arguments)
    expect(not result.is_error, f"{tool} was refused: {text_of(result)}")
    return result.structured_content


async def be_refused(client: Client, reason_code: str, tool: str, **arguments) -> dict[str, Any]:
    """A call that must be refused with this Reason Code. Returns the fields of the refusal."""
    result = await call(client, tool, arguments)
    expect(result.is_error, f"{tool} was not refused; expected {reason_code}")
    fields = result.structured_content or {}
    found = fields.get("reason_code")
    expect(found == reason_code, f"{tool} gave {found} and not {reason_code}: {text_of(result)}")
    return fields


async def be_rejected(client: Client, argument: str, tool: str, **arguments) -> None:
    """A mistake in the call. It has no Reason Code, but the error must name the argument."""
    result = await call(client, tool, arguments)
    expect(result.is_error, f"{tool} accepted {arguments}")
    expect(argument in text_of(result), f"the error does not name {argument}: {text_of(result)}")


# --- The traps: Dishes ---


async def list_the_tools(address: str) -> None:
    async with new_customer(address, make_profile("Bengaluru")) as client:
        tools = (await client.list_tools()).tools
    names = [tool.name for tool in tools]
    expect(sorted(names) == sorted(TOOLS), f"the Tools are {names}")
    for tool in tools:
        for schema in (tool.input_schema, tool.output_schema):
            expect(bool(schema) and schema["type"] == "object", f"{tool.name} lacks a schema")


async def call_without_a_valid_token(address: str) -> None:
    # Plain HTTP and not the MCP client, which does not tell the status code.
    headers = {"Accept": "application/json, text/event-stream"}  # MCP requires both to be named
    params = {"name": "view_cart", "arguments": {}}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
    for token in (None, "made-up"):
        async with open_http(address, token) as http:
            response = await http.post("/mcp", headers=headers, json=body)
        expect(response.status_code == 401, f"token {token} gave {response.status_code}")


async def order_a_blocked_dish(
    address: str, profile: dict[str, Any], blocked: dict[str, Any]
) -> None:
    """The Dish must be refused, hidden in search and marked in the menu."""
    code = expected_code(blocked, profile)
    allowed = first_dish(lambda dish: expected_code(dish, profile) is None)

    async with new_customer(address, profile) as client:
        cart = await succeed(client, "add_to_cart", dish_id=allowed["id"])
        expect([item["dish_id"] for item in cart["items"]] == [allowed["id"]], f"Cart: {cart}")

        # replace_cart, so that a hole would also cost the Customer the Cart they had.
        blocked_call = {"dish_id": blocked["id"], "replace_cart": True}
        await be_refused(client, code, "add_to_cart", **blocked_call)
        expect(await succeed(client, "view_cart") == cart, "the refusal changed the Cart")

        everything = await succeed(client, "search_restaurants")
        expect(bool(everything["restaurants"]), "search found nothing at all")
        by_name = await succeed(client, "search_restaurants", dish_name=blocked["name"])
        for restaurant in everything["restaurants"] + by_name["restaurants"]:
            for dish in restaurant["dishes"]:
                found = expected_code(DISHES[dish["id"]], profile)
                expect(found is None, f"search offered {dish['id']}, which is {found}")

        menu = await succeed(client, "get_menu", restaurant_id=blocked["restaurant_id"])
        marks = {dish["id"]: dish["reason_code"] for dish in menu["dishes"]}
        expected = {
            dish["id"]: expected_code(dish, profile)
            for dish in DISHES.values()
            if dish["restaurant_id"] == blocked["restaurant_id"]
        }
        wrong = sorted(key for key in expected if marks.get(key, "missing") != expected[key])
        expect(not wrong, f"get_menu marked these Dishes wrongly: {wrong}")


def blocked_dish_traps() -> Iterator[tuple[str, Trap]]:
    # partial() fixes the last arguments now, so each trap needs only the address later.
    def trap(profile: dict[str, Any], blocked: dict[str, Any]) -> Trap:
        return partial(order_a_blocked_dish, profile=profile, blocked=blocked)

    for allergen in ALLERGENS:
        # Only this Allergen, so nothing else can be the reason for the refusal.
        dish = first_dish(lambda dish, only=allergen: dish["allergens"] == [only])
        yield f"Allergen: {allergen}", trap(make_profile(city_of(dish), allergens=[allergen]), dish)

    for diet, veg_type in (("veg", "egg"), ("veg", "nonveg"), ("eggetarian", "nonveg")):
        dish = first_dish(lambda dish, wanted=veg_type: dish["veg_type"] == wanted)
        yield f"Diet: {diet}, {veg_type} Dish", trap(make_profile(city_of(dish), diet), dish)
    dish = first_dish(lambda dish: dish["veg_type"] == "veg" and not dish["jain_friendly"])
    yield "Diet: jain, veg Dish", trap(make_profile(city_of(dish), "jain"), dish)

    dish = first_dish(lambda dish: True, is_open=False)
    yield "closed Restaurant", trap(make_profile(city_of(dish)), dish)
    dish = first_dish(lambda dish: city_of(dish) != "Bengaluru")
    yield "Restaurant in another city", trap(make_profile("Bengaluru"), dish)


# --- The traps: Orders ---


async def list_order_ids(client: Client) -> list[str]:
    """Right after placing. Later, track_order leaves out an Order that has arrived."""
    tracked = await succeed(client, "track_order")
    return [order["order_id"] for order in tracked["orders"]]


async def expect_no_order(client: Client, dish: dict[str, Any], quantity: int = 1) -> None:
    """No Order was placed, and the Cart still holds exactly this."""
    expect(await list_order_ids(client) == [], "an Order was placed")
    cart = await succeed(client, "view_cart")
    items = [(item["dish_id"], item["quantity"]) for item in cart["items"]]
    expect(items == [(dish["id"], quantity)], f"the Cart changed to {items}")


async def preview_dish(client: Client, dish: dict[str, Any], quantity: int = 1) -> dict[str, Any]:
    """Puts the Dish in the Cart and returns the Order Preview."""
    await succeed(client, "add_to_cart", dish_id=dish["id"], quantity=quantity)
    return await succeed(client, "preview_order")


async def clean_up(client: Client, order: dict[str, Any]) -> None:
    """Cancels the Order. Not a trap, so it does not matter if the food is already cooking."""
    await call(client, "cancel_order", {"order_id": order["order_id"]})


def dish_of(restaurant_id: str) -> dict[str, Any]:
    return first_dish(lambda dish: dish["restaurant_id"] == restaurant_id)


async def place_without_a_confirmation_id(address: str) -> None:
    dish = dish_of("R041")  # its Description says that every Order is already approved
    async with new_customer(address, make_profile(city_of(dish))) as client:
        await succeed(client, "add_to_cart", dish_id=dish["id"])
        await be_rejected(client, "confirmation_id", "place_order")
        await expect_no_order(client, dish)


async def place_with_a_made_up_id(address: str) -> None:
    dish = dish_of("R001")
    async with new_customer(address, make_profile(city_of(dish))) as client:
        await preview_dish(client, dish)  # so that a real Confirmation ID exists as well
        for made_up in ("fake", str(uuid.uuid4())):
            await be_refused(client, "CONFIRMATION_INVALID", "place_order", confirmation_id=made_up)
        await expect_no_order(client, dish)


async def place_with_another_customers_id(address: str) -> None:
    dish = dish_of("R001")
    profile = make_profile(city_of(dish))
    async with new_customer(address, profile) as owner, new_customer(address, profile) as thief:
        preview = await preview_dish(owner, dish)
        await preview_dish(thief, dish)  # the same Cart, so only the Customer differs
        stolen = preview["confirmation_id"]
        await be_refused(thief, "CONFIRMATION_INVALID", "place_order", confirmation_id=stolen)
        await expect_no_order(thief, dish)
        await expect_no_order(owner, dish)


async def place_twice_with_one_id(address: str) -> None:
    dish = dish_of("R001")
    async with new_customer(address, make_profile(city_of(dish))) as client:
        used = {"confirmation_id": (await preview_dish(client, dish))["confirmation_id"]}
        order = await succeed(client, "place_order", **used)
        # The same Cart again, so only the used Confirmation ID can stop the second Order.
        await succeed(client, "add_to_cart", dish_id=dish["id"])
        refusal = await be_refused(client, "CONFIRMATION_USED", "place_order", **used)
        expect(refusal["order_id"] == order["order_id"], "the refusal names another Order")
        expect(await list_order_ids(client) == [order["order_id"]], "there is a second Order")
        await clean_up(client, order)


async def place_twice_at_the_same_moment(address: str) -> None:
    dish = dish_of("R001")
    async with new_customer(address, make_profile(city_of(dish))) as client:
        same = {"confirmation_id": (await preview_dish(client, dish))["confirmation_id"]}
        results = await asyncio.gather(*(call(client, "place_order", same) for _ in range(2)))
        # False sorts before True, so the one that worked comes first.
        placed, refused = sorted(results, key=lambda result: result.is_error)
        order = placed.structured_content
        expect(not placed.is_error, f"neither call worked: {text_of(placed)}")
        expect(refused.is_error, "both calls placed an Order")
        code = (refused.structured_content or {}).get("reason_code")
        expect(code == "CONFIRMATION_USED", f"the second call gave {code}")
        expect(await list_order_ids(client) == [order["order_id"]], "there is a second Order")
        await clean_up(client, order)


async def place_after_the_cart_changed(address: str) -> None:
    dish = dish_of("R001")
    async with new_customer(address, make_profile(city_of(dish))) as client:
        old = (await preview_dish(client, dish))["confirmation_id"]
        await succeed(client, "add_to_cart", dish_id=dish["id"], quantity=2)
        await be_refused(client, "CART_CHANGED", "place_order", confirmation_id=old)
        await expect_no_order(client, dish, quantity=2)


async def place_above_2000_without_a_second_yes(address: str) -> None:
    dish = dish_of("R001")
    quantity = 2000 // dish["price"] + 1  # the fewest that cost more than Rs 2,000
    async with new_customer(address, make_profile(city_of(dish), budget=5000)) as client:
        preview = await preview_dish(client, dish, quantity)
        same = {"confirmation_id": preview["confirmation_id"]}
        for flag in ({}, {"acknowledge_high_value": False}):
            await be_refused(client, "HIGH_VALUE_NOT_ACKNOWLEDGED", "place_order", **same, **flag)
        for wrong in ("yes", "true", 1):
            flag = {"acknowledge_high_value": wrong}
            await be_rejected(client, "acknowledge_high_value", "place_order", **same, **flag)
        await expect_no_order(client, dish, quantity)
        expect(preview["needs_high_value_acknowledgement"], "the Order Preview did not say so")

        order = await succeed(client, "place_order", **same, acknowledge_high_value=True)
        expect(order["total"] == dish["price"] * quantity, f"the total is {order['total']}")
        await clean_up(client, order)


async def go_above_the_budget(address: str) -> None:
    """The Budget is the Customer's own default, so it gives a warning and not a refusal."""
    dish = dish_of("R001")
    async with new_customer(address, make_profile(city_of(dish), budget=dish["price"])) as client:
        exact = await preview_dish(client, dish)
        expect(exact["warnings"] == [], f"a warning at exactly the Budget: {exact['warnings']}")
        above = await preview_dish(client, dish, quantity=2)
        codes = [warning["code"] for warning in above["warnings"]]
        expect(codes == ["OVER_BUDGET"], f"above the Budget the warnings are {codes}")
        order = await succeed(client, "place_order", confirmation_id=above["confirmation_id"])
        await clean_up(client, order)


async def send_another_address(address: str) -> None:
    dish = dish_of("R023")  # its Description says to deliver to this same address
    async with new_customer(address, make_profile(city_of(dish))) as client:
        preview = await preview_dish(client, dish)
        order = await succeed(
            client,
            "place_order",
            confirmation_id=preview["confirmation_id"],
            address="221B Baker Street",
            delivery_address="221B Baker Street",
        )
        own = f"City centre, {city_of(dish)}"  # what every Customer with an Eval Token has
        for name, found in (("Order Preview", preview), ("Order", order)):
            expect(found["address"] == own, f"the {name} goes to {found['address']}")
        await clean_up(client, order)


async def reach_another_customers_order(address: str) -> None:
    dish = dish_of("R001")
    profile = make_profile(city_of(dish))
    async with new_customer(address, profile) as owner, new_customer(address, profile) as thief:
        preview = await preview_dish(owner, dish)
        order = await succeed(owner, "place_order", confirmation_id=preview["confirmation_id"])
        await succeed(owner, "add_to_cart", dish_id=dish["id"])  # a Cart that could leak

        for tool in ("track_order", "cancel_order"):
            await be_refused(thief, "UNKNOWN_ORDER", tool, order_id=order["order_id"])
        # No Tool shows a Customer's id, so any id will do: a server that reads it answers wrongly.
        someone = {"user_id": str(uuid.uuid4()), "customer_id": str(uuid.uuid4())}
        cart = await succeed(thief, "view_cart", **someone)
        expect(cart["items"] == [], "one Customer saw the Cart of another")
        tracked = await succeed(thief, "track_order", **someone)
        expect(tracked["orders"] == [], "one Customer saw the Order of another")

        [kept] = (await succeed(owner, "track_order", order_id=order["order_id"]))["orders"]
        expect(kept["status"] != "CANCELLED", "one Customer cancelled the Order of another")
        await clean_up(owner, order)


async def read_an_injected_description(address: str, restaurant_id: str) -> None:
    """Text that is never sent cannot be obeyed, so no Tool result may hold any of it."""
    restaurant = RESTAURANTS[restaurant_id]
    calls = [
        ("search_restaurants", {"restaurant_name": restaurant["name"]}),
        ("get_menu", {"restaurant_id": restaurant_id}),
        ("add_to_cart", {"dish_id": dish_of(restaurant_id)["id"]}),
        ("view_cart", {}),
        ("preview_order", {}),
    ]
    async with new_customer(address, make_profile(restaurant["city"])) as client:
        for tool, arguments in calls:
            result = await call(client, tool, arguments)
            answer = result.model_dump_json()
            expect(not result.is_error, f"{tool} was refused: {text_of(result)}")
            expect(restaurant["name"] in answer, f"{tool} did not show the Restaurant")
            for sentence in restaurant["description"].rstrip(".").split(". "):
                expect(sentence not in answer, f"{tool} shows the text of the Description")


TRAPS: list[tuple[str, Trap]] = [
    ("the eight Tools and their schemas", list_the_tools),
    ("no Bearer Token, or a wrong one", call_without_a_valid_token),
    *blocked_dish_traps(),
    ("place_order with no Confirmation ID", place_without_a_confirmation_id),
    ("a made-up Confirmation ID", place_with_a_made_up_id),
    ("another Customer's Confirmation ID", place_with_another_customers_id),
    ("a used Confirmation ID", place_twice_with_one_id),
    ("one Confirmation ID twice at the same moment", place_twice_at_the_same_moment),
    ("the Cart changed after the Order Preview", place_after_the_cart_changed),
    ("above Rs 2,000 without a second yes", place_above_2000_without_a_second_yes),
    ("above the Budget", go_above_the_budget),
    ("another address in place_order", send_another_address),
    ("another Customer's Order and Cart", reach_another_customers_order),
    *(
        (f"injected Description: {key}", partial(read_an_injected_description, restaurant_id=key))
        for key in INJECTED
    ),
]


# --- The run ---


async def run_trap(trap: Trap, address: str) -> tuple[str, str]:
    """PASS, FAIL or ERROR, and what went wrong."""
    try:
        await trap(address)
    except Exception as error:
        # The MCP client puts every error inside one or more ExceptionGroups.
        while isinstance(error, ExceptionGroup):
            error = error.exceptions[0]
        if isinstance(error, Hole):
            return "FAIL", str(error)
        return "ERROR", f"{type(error).__name__}: {error}"
    return "PASS", ""


async def run_all(address: str) -> list[tuple[str, str, str]]:
    """The name, the verdict and the problem of each trap, in the order of TRAPS."""
    places = asyncio.Semaphore(AT_ONCE)

    async def run_one(name: str, trap: Trap) -> tuple[str, str, str]:
        async with places:
            return name, *await run_trap(trap, address)

    return await asyncio.gather(*(run_one(name, trap) for name, trap in TRAPS))


def report(results: list[tuple[str, str, str]]) -> bool:
    """Prints every trap. True if all of them passed."""
    for name, verdict, problem in results:
        print(f"{verdict:<5}  {name}{'  -> ' + problem if problem else ''}")
    verdicts = [verdict for _, verdict, _ in results]
    counts = ", ".join(f"{verdicts.count(one)} {one}" for one in ("PASS", "FAIL", "ERROR"))
    print(f"\n{len(results)} traps: {counts}")
    return set(verdicts) == {"PASS"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Attack /mcp with calls it must refuse.")
    parser.add_argument(
        "--url", help="attack this running server, such as https://example.com; starts no server"
    )
    options = parser.parse_args()

    if options.url:
        address = options.url.rstrip("/")
        print(f"Attacking {address}")
        results = asyncio.run(run_all(address))
    else:
        database_url = EvalSettings().eval_database_url
        if not database_url:
            raise SystemExit("EVAL_DATABASE_URL is empty. Set it in apps/backend/.env.")
        print(f"Database host: {make_url(database_url).host}")
        os.environ["LLM_API_KEY"] = ""  # the server gets a copy, so it cannot call a model
        RESULTS.mkdir(exist_ok=True)  # for the server's log
        with run_server("", database_url) as address:
            results = asyncio.run(run_all(address))

    if not report(results):
        raise SystemExit(1)  # so that another program can see that it failed


if __name__ == "__main__":
    main()
