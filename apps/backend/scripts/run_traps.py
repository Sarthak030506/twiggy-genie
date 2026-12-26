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

AT_ONCE = 5  # traps run at the same time
TIMEOUT = 60  # seconds; a database that has gone to sleep needs a while

RESTAURANTS = {row["id"]: row for row in read_rows("restaurants.json")}
DISHES = {row["id"]: row for row in read_rows("dishes.json")}
ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]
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


# --- The traps ---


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


TRAPS: list[tuple[str, Trap]] = [
    ("the eight Tools and their schemas", list_the_tools),
    ("no Bearer Token, or a wrong one", call_without_a_valid_token),
    *blocked_dish_traps(),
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
