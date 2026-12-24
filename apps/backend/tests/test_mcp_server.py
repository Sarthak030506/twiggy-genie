"""Who may call /mcp, and that it lives next to REST without disturbing it.

The Tools themselves are tested in test_mcp_tools.py and test_mcp_orders.py.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.models import (
    Address,
    BearerToken,
    Cart,
    CartItem,
    Customer,
    Dish,
    Profile,
    Restaurant,
)
from app.services import cart
from tests.test_auth_routes import sign_up
from tests.test_cart_routes import EMPTY, put
from tests.test_catalogue_models import make_dish, make_restaurant
from tests.test_eval_token_routes import REQUEST


async def post_mcp(client: AsyncClient, headers: dict, method: str, **params) -> Response:
    """One MCP request, as an MCP Client sends it, but with no `initialize` before it."""
    accept = {"Accept": "application/json, text/event-stream"}  # MCP requires both to be named
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return await client.post("/mcp", headers=accept | headers, json=body)


async def call_tool(client: AsyncClient, headers: dict, tool: str, **arguments) -> dict:
    """The whole result of the Tool, with isError, content and structuredContent."""
    response = await post_mcp(client, headers, "tools/call", name=tool, arguments=arguments)
    assert response.status_code == 200
    return response.json()["result"]


async def test_a_tool_returns_the_callers_own_cart(
    mcp_client: AsyncClient, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    asha = await sign_up(mcp_client)
    ravi = await sign_up(mcp_client, email="ravi@example.com")
    ashas_cart = (await put(mcp_client, asha, "D0001", quantity=2)).json()

    result = await call_tool(mcp_client, asha, "view_cart")

    assert result["isError"] is False
    assert result["structuredContent"] == ashas_cart
    [text] = result["content"]
    assert json.loads(text["text"]) == ashas_cart
    assert (await call_tool(mcp_client, ravi, "view_cart"))["structuredContent"] == EMPTY


async def test_two_customers_at_the_same_time_each_get_their_own_cart(
    engine: AsyncEngine, started_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Needs two real connections, so its commits are real and it deletes its rows at the end."""
    monkeypatch.setattr("app.core.database.get_engine", lambda: engine)
    both_inside = asyncio.Barrier(2)
    view_cart = cart.view_cart

    async def wait_then_view_cart(*args):
        await both_inside.wait()  # neither call goes on until both know who their Customer is
        return await view_cart(*args)

    try:
        async with AsyncSession(engine) as session:
            session.add(make_restaurant())
            await session.flush()
            session.add(make_dish())
            await session.commit()
        async with AsyncClient(
            transport=ASGITransport(started_app), base_url="http://localhost"
        ) as client:
            asha = await sign_up(client)
            ravi = await sign_up(client, email="ravi@example.com")
            await put(client, asha, "D0001", quantity=1)
            await put(client, ravi, "D0001", quantity=2)

            monkeypatch.setattr(cart, "view_cart", wait_then_view_cart)
            async with asyncio.timeout(20):  # one call alone would wait at the barrier for ever
                results = await asyncio.gather(
                    call_tool(client, asha, "view_cart"), call_tool(client, ravi, "view_cart")
                )
        carts = [result["structuredContent"]["items"] for result in results]
        assert [[item["quantity"] for item in items] for items in carts] == [[1], [2]]
    finally:
        async with AsyncSession(engine) as session:
            # In this order, because each table is pointed to by the ones before it.
            tables = (CartItem, Cart, Profile, Address, BearerToken, Customer, Dish, Restaurant)
            for table in tables:
                await session.execute(delete(table))
            await session.commit()


async def assert_refused(
    client: AsyncClient, headers: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Calls a Tool. The answer must be a 401, and the Tool must not have run."""
    calls = []

    async def record_call(*args) -> None:
        calls.append(args)

    with monkeypatch.context() as patch:  # only for this one call
        patch.setattr(cart, "view_cart", record_call)
        response = await post_mcp(client, headers, "tools/call", name="view_cart", arguments={})

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer")
    assert calls == []


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer"},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer made-up"},
    ],
)
async def test_a_missing_or_unknown_token_gives_401(
    mcp_client: AsyncClient, monkeypatch: pytest.MonkeyPatch, headers: dict
) -> None:
    await assert_refused(mcp_client, headers, monkeypatch)


async def test_an_expired_token_gives_401(
    mcp_client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = await sign_up(mcp_client)
    await session.execute(
        update(BearerToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await session.commit()

    await assert_refused(mcp_client, headers, monkeypatch)


async def test_after_logout_the_token_gives_401(
    mcp_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = await sign_up(mcp_client)
    assert (await call_tool(mcp_client, headers, "view_cart"))["isError"] is False

    await mcp_client.post("/api/auth/logout", headers=headers)

    await assert_refused(mcp_client, headers, monkeypatch)


async def test_an_eval_token_works(mcp_client: AsyncClient) -> None:
    token = (await mcp_client.post("/api/eval/token", json=REQUEST)).json()["token"]

    result = await call_tool(mcp_client, {"Authorization": f"Bearer {token}"}, "view_cart")

    assert result["structuredContent"] == EMPTY


async def test_a_call_works_with_or_without_initialize(mcp_client: AsyncClient) -> None:
    headers = await sign_up(mcp_client)
    assert (await call_tool(mcp_client, headers, "view_cart"))["isError"] is False

    response = await post_mcp(
        mcp_client,
        headers,
        "initialize",
        protocolVersion="2025-06-18",
        capabilities={},
        clientInfo={"name": "test", "version": "1"},
    )

    assert response.status_code == 200
    assert response.json()["result"]["serverInfo"]["name"] == "Twiggy Genie"
    assert "Mcp-Session-Id" not in response.headers  # the server keeps no sessions
    assert (await call_tool(mcp_client, headers, "view_cart"))["isError"] is False


@pytest.mark.parametrize(
    ("host", "status_code"),
    [("localhost", 200), ("localhost:8000", 200), ("127.0.0.1:8000", 200), ("example.com", 421)],
)
async def test_only_a_listed_hostname_is_accepted(
    mcp_client: AsyncClient, host: str, status_code: int
) -> None:
    headers = await sign_up(mcp_client)

    response = await post_mcp(mcp_client, headers | {"Host": host}, "tools/list")

    assert response.status_code == status_code


async def test_rest_still_answers_for_itself(mcp_client: AsyncClient) -> None:
    unknown = await mcp_client.get("/api/unknown")
    assert (unknown.status_code, unknown.json()) == (404, {"detail": "Not Found"})
    wrong_method = await mcp_client.delete("/api/cart")
    assert (wrong_method.status_code, wrong_method.json()) == (
        405,
        {"detail": "Method Not Allowed"},
    )
