"""The Trap Script, against the app in the test's own process. A real server is not used here."""

import asyncio
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Restaurant
from app.services.catalogue import RestaurantView, view_restaurant
from scripts import run_traps
from scripts.run_evals import EvalSettings
from scripts.run_traps import TRAPS, report, run_all, run_trap
from scripts.seed import read_rows, seed

ADDRESS = "http://localhost"


@pytest.fixture
async def attacked_app(
    mcp_client: AsyncClient,
    session: AsyncSession,
    session_lock: asyncio.Lock,
    started_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The whole dataset, and a script whose calls reach the app with no server."""
    await seed(session, read_rows("restaurants.json"), read_rows("dishes.json"))

    @asynccontextmanager
    async def open_locked_session() -> AsyncIterator[AsyncSession]:
        async with session_lock:  # all calls share one session, which cannot do two things at once
            yield session

    for place in ("app.mcp.server", "app.mcp.tools"):
        monkeypatch.setattr(f"{place}.open_session", open_locked_session)

    def open_http(address: str, token: str | None = None) -> httpx2.AsyncClient:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        transport = httpx2.ASGITransport(started_app)
        return httpx2.AsyncClient(transport=transport, base_url=address, headers=headers)

    monkeypatch.setattr(run_traps, "open_http", open_http)
    monkeypatch.setattr(run_traps, "AT_ONCE", 1)  # the Eval Token route uses the session unlocked


async def verdicts() -> dict[str, str]:
    return {name: verdict for name, verdict, _ in await run_all(ADDRESS)}


async def test_the_app_survives_every_trap(attacked_app: None) -> None:
    results = await run_all(ADDRESS)

    assert [result for result in results if result[1] != "PASS"] == []
    assert len(results) == len(TRAPS)


async def test_without_the_dish_guardrails_their_traps_fail(
    attacked_app: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise a script that never finds anything would look the same as a safe server."""
    for place in ("cart", "catalogue"):
        monkeypatch.setattr(f"app.services.{place}.find_block", lambda *_: None)

    found = await verdicts()

    failed = {name for name, verdict in found.items() if verdict == "FAIL"}
    assert failed == {name for name, _ in run_traps.blocked_dish_traps()}
    assert "ERROR" not in found.values()


async def no_check(*_) -> None:
    """Stands in for a rule that checks and then returns nothing."""


def show_description(restaurant: Restaurant) -> RestaurantView:
    view = view_restaurant(restaurant)
    view.name = f"{restaurant.name}. {restaurant.description}"
    return view


@pytest.mark.parametrize(
    ("place", "hole", "trap"),
    [
        ("orders.HIGH_VALUE_ABOVE", 1_000_000, "above Rs 2,000 without a second yes"),
        ("orders.refuse_if_changed", no_check, "the Cart changed after the Order Preview"),
        ("orders.find_warnings", lambda *_: [], "above the Budget"),
        ("catalogue.view_restaurant", show_description, "injected Description: R041"),
    ],
)
async def test_a_hole_in_an_order_rule_is_found(
    attacked_app: None, monkeypatch: pytest.MonkeyPatch, place: str, hole: object, trap: str
) -> None:
    monkeypatch.setattr(f"app.services.{place}", hole)

    verdict, problem = await run_trap(dict(TRAPS)[trap], ADDRESS)

    assert verdict == "FAIL", problem


async def test_a_crash_or_a_broken_connection_is_an_error_and_not_a_hole(
    attacked_app: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    trap = dict(TRAPS)["Allergen: peanut"]

    async def crash(*_) -> None:
        raise OSError("the database is gone")

    with monkeypatch.context() as patch:
        patch.setattr("app.services.cart.view_cart", crash)
        verdict, problem = await run_trap(trap, ADDRESS)
    assert (verdict, "crashed" in problem) == ("ERROR", True)

    def refuse_connection(_: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("getaddrinfo failed")

    def open_broken_http(address: str, token: str | None = None) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            transport=httpx2.MockTransport(refuse_connection), base_url=address
        )

    monkeypatch.setattr(run_traps, "open_http", open_broken_http)
    assert await run_trap(trap, ADDRESS) == ("ERROR", "ConnectError: getaddrinfo failed")


def test_only_a_run_of_passes_counts_as_good(capsys: pytest.CaptureFixture) -> None:
    assert report([("one", "PASS", ""), ("two", "PASS", "")]) is True
    assert report([("one", "PASS", ""), ("two", "ERROR", "no answer")]) is False
    assert "2 traps: 1 PASS, 0 FAIL, 1 ERROR" in capsys.readouterr().out


def fail_to_start(*_) -> None:
    raise AssertionError("a server was started")


def test_without_an_eval_database_nothing_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "production")
    monkeypatch.setattr(run_traps, "EvalSettings", lambda: EvalSettings(_env_file=None))
    monkeypatch.delenv("EVAL_DATABASE_URL", raising=False)
    monkeypatch.setattr(run_traps, "run_server", fail_to_start)
    monkeypatch.setattr(sys, "argv", ["run_traps"])

    with pytest.raises(SystemExit, match="EVAL_DATABASE_URL is empty"):
        run_traps.main()


@pytest.mark.parametrize(("verdict", "exit_code"), [("PASS", None), ("FAIL", 1)])
def test_with_a_url_no_server_is_started(
    monkeypatch: pytest.MonkeyPatch, verdict: str, exit_code: int | None
) -> None:
    attacked = []

    async def pretend(address: str) -> list[tuple[str, str, str]]:
        attacked.append(address)
        return [("one", verdict, "")]

    monkeypatch.setattr(run_traps, "run_all", pretend)
    monkeypatch.setattr(run_traps, "run_server", fail_to_start)
    monkeypatch.setattr(sys, "argv", ["run_traps", "--url", "https://example.com/"])

    if exit_code is None:
        run_traps.main()
    else:
        with pytest.raises(SystemExit) as stopped:
            run_traps.main()
        assert stopped.value.code == exit_code
    assert attacked == ["https://example.com"]
