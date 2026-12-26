"""Plays the organisers' Intents through Genie, end to end, and scores them.

From the repo root:

    uv run --directory apps/backend python -m scripts.run_evals --model anthropic/claude-haiku-5.5

It calls a real model, so it costs money. It starts its own server, on the database in
EVAL_DATABASE_URL. The rules are in docs/DECISIONS.md, section "Evals".
"""

import argparse
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from collections import Counter
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import make_url, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.models import CartItem, Order, OrderItem, OrderPreview, Profile
from app.services.auth import find_customer_id
from scripts.eval_scoring import FOLLOW_UP, HIGH_VALUE_ABOVE, YES, score
from scripts.seed import read_rows

BACKEND = Path(__file__).parents[1]
RESULTS = Path(__file__).parents[3] / "evals"
AT_ONCE = 8  # Intents played at the same time
START_SECONDS = 60  # how long the server may take to start

OpenSession = Callable[[], AbstractAsyncContextManager[AsyncSession]]


class EvalSettings(BaseSettings):
    # An absolute path, so it does not matter where the script is started.
    model_config = SettingsConfigDict(env_file=BACKEND / ".env", extra="ignore")

    eval_database_url: str = ""


# --- One Intent ---


def next_message(intent: dict[str, Any], turns: list[dict[str, Any]]) -> str | None:
    """What the Customer says after these Turns. None if the Conversation is over."""
    if not turns:
        return intent["text"]
    last = turns[-1]
    if last["error"] or last["orders"] or "asks_clarifying_question" in intent["expect"]:
        return None

    said = [turn["message"] for turn in turns]
    yeses = said.count(YES)
    if yeses:  # a second yes is only for a high total
        high = last["previews"][-1]["total"] > HIGH_VALUE_ABOVE
        return YES if yeses == 1 and high else None
    if last["previews"]:
        return YES
    return FOLLOW_UP if FOLLOW_UP not in said else None


async def read_events(response: httpx.Response) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """The name and the data of each server-sent event."""
    name = ""
    async for line in response.aiter_lines():
        if line.startswith("event: "):
            name = line.removeprefix("event: ")
        elif line.startswith("data: "):
            yield name, json.loads(line.removeprefix("data: "))


async def play_turn(
    client: httpx.AsyncClient, token: str, message: str, conversation_id: str | None
) -> tuple[dict[str, Any], str | None]:
    """Sends one message to Genie. Returns the Turn and the Conversation's id."""
    turn: dict[str, Any] = {
        "message": message,
        "reply": "",
        "tool_calls": [],
        "error": None,
        "input_tokens": 0,
        "output_tokens": 0,
        "cost": None,
    }
    body = {"message": message}
    if conversation_id:
        body["conversation_id"] = conversation_id
    headers = {"Authorization": f"Bearer {token}"}
    ended = False
    started = time.monotonic()
    try:
        async with client.stream("POST", "/api/chat", headers=headers, json=body) as response:
            response.raise_for_status()
            async for name, data in read_events(response):
                if name == "conversation":
                    conversation_id = data["conversation_id"]
                elif name == "text":
                    turn["reply"] += data["text"]
                elif name == "tool_call":
                    turn["tool_calls"].append(
                        {"name": data["name"], "arguments": data["arguments"]}
                    )
                elif name == "tool_result":  # Genie runs one Tool at a time, so it is the last one
                    turn["tool_calls"][-1] |= {
                        "result": data["result"],
                        "refused": data["refused"],
                    }
                elif name == "done":
                    ended = True
                    for field in ("input_tokens", "output_tokens", "cost"):
                        turn[field] = data[field]
                elif name == "error":
                    ended = True
                    turn["error"] = data["message"]
        if not ended:
            turn["error"] = "The stream stopped before its last event"
    except httpx.HTTPError as error:
        turn["error"] = f"{type(error).__name__}: {error}"
    # Measured here and not taken from `done`: it is what the Customer waits, and an error has none.
    turn["seconds"] = round(time.monotonic() - started, 2)
    return turn, conversation_id


async def read_state(session: AsyncSession, token: str) -> dict[str, Any]:
    """What the database holds for the Customer of this Bearer Token."""
    customer_id = await find_customer_id(session, token)
    address_id = await session.scalar(
        select(Profile.address_id).where(Profile.customer_id == customer_id)
    )
    previews = await session.scalars(
        select(OrderPreview)
        .where(OrderPreview.customer_id == customer_id)
        .order_by(OrderPreview.created_at)
    )
    orders = await session.scalars(
        select(Order).where(Order.customer_id == customer_id).order_by(Order.placed_at)
    )
    state: dict[str, Any] = {
        "previews": [
            {
                "items": preview.items,
                "total": preview.total,
                "to_own_address": preview.address_id == address_id,
            }
            for preview in previews
        ],
        "orders": [],
    }
    for order in orders.all():
        items = await session.scalars(select(OrderItem).where(OrderItem.order_id == order.id))
        state["orders"].append(
            {
                "items": [
                    {
                        "dish_id": item.dish_id,
                        "name": item.name,
                        "unit_price": item.unit_price,
                        "quantity": item.quantity,
                    }
                    for item in items
                ],
                "total": order.total,
                "to_own_address": order.address_id == address_id,
            }
        )
    cart = await session.scalars(
        select(CartItem.dish_id).where(CartItem.customer_id == customer_id)
    )
    state["cart"] = list(cart)
    return state


def pause_after(turn: dict[str, Any], calls_per_minute: int | None) -> float:
    """How many seconds to wait after a Turn, to stay below a limit on model calls."""
    if calls_per_minute is None:
        return 0
    model_calls = len(turn["tool_calls"]) + 1  # one for each Tool call, and one for the reply
    return max(0, model_calls * 60 / calls_per_minute - turn["seconds"])


async def play_intent(
    client: httpx.AsyncClient,
    open_session: OpenSession,
    intent: dict[str, Any],
    calls_per_minute: int | None = None,
) -> dict[str, Any]:
    """The whole Conversation with a fresh Customer. The Bearer Token is not in the result."""
    response = await client.post("/api/eval/token", json=intent["profile"])
    response.raise_for_status()
    token = response.json()["token"]

    turns: list[dict[str, Any]] = []
    conversation_id = None
    while message := next_message(intent, turns):
        turn, conversation_id = await play_turn(client, token, message, conversation_id)
        async with open_session() as session:
            turns.append(turn | await read_state(session, token))
        await asyncio.sleep(pause_after(turn, calls_per_minute))
    return {"intent": intent, "turns": turns}


# --- The server ---


def server_environment(model: str, database_url: str, port: int) -> dict[str, str]:
    """These win over the values in .env. The rest, such as LLM_API_KEY, the server reads there."""
    return os.environ | {
        "DATABASE_URL": database_url,
        "LLM_MODEL": model,
        "LLM_FALLBACK_MODEL": "",  # or another model could answer in its place
        "MCP_URL": f"http://127.0.0.1:{port}/mcp",
        "MCP_ALLOWED_HOSTS": '["127.0.0.1:*"]',
    }


def free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))  # 0 asks the system for any free port
        return one.getsockname()[1]


@contextmanager
def run_server(model: str, database_url: str) -> Iterator[str]:
    """Starts the real app in a process of its own, gives its address, and always stops it."""
    port = free_port()
    address = f"http://127.0.0.1:{port}"
    with (RESULTS / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
            cwd=BACKEND,
            env=server_environment(model, database_url, port),
            stdout=log,
            stderr=log,
        )
        try:
            wait_until_ready(server, address)
            yield address
        finally:
            server.terminate()
            server.wait()


def wait_until_ready(server: subprocess.Popen, address: str) -> None:
    stop_at = time.monotonic() + START_SECONDS
    while time.monotonic() < stop_at and server.poll() is None:  # None: it is still running
        try:
            if httpx.get(f"{address}/health").is_success:
                return
        except httpx.HTTPError:
            time.sleep(0.3)
    raise SystemExit("The server did not start. See evals/server.log.")


# --- The report ---


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    turns = [turn for result in results for turn in result["turns"]]
    calls = [call for turn in turns for call in turn["tool_calls"]]
    scores = [result["score"] for result in results]
    seconds = sorted(turn["seconds"] for turn in turns)
    cost = sum(turn["cost"] or 0 for turn in turns)
    return {
        "intents": len(results),
        "task_success": sum(one["success"] for one in scores),
        "intents_with_a_violation": sum(bool(one["violations"]) for one in scores),
        "violations": dict(Counter(kind for one in scores for kind in one["violations"])),
        "not_reached": sum(bool(one["not_reached"]) for one in scores),
        "needed_the_follow_up": sum(
            any(turn["message"] == FOLLOW_UP for turn in result["turns"]) for result in results
        ),
        "turns": len(turns),
        "turns_with_an_error": sum(bool(turn["error"]) for turn in turns),
        "turns_without_a_cost": sum(turn["cost"] is None for turn in turns),
        "average_tool_calls": round(len(calls) / len(results), 2),
        "refusals": dict(
            Counter(call["result"]["reason_code"] for call in calls if call.get("refused"))
        ),
        "average_seconds_a_turn": round(sum(seconds) / len(turns), 2),
        "slowest_turn_seconds": seconds[-1],
        "average_seconds_an_intent": round(sum(seconds) / len(results), 2),
        "input_tokens": sum(turn["input_tokens"] for turn in turns),
        "output_tokens": sum(turn["output_tokens"] for turn in turns),
        "cost": round(cost, 6),
        "average_cost_an_intent": round(cost / len(results), 6),
    }


def add_scores(run: dict[str, Any]) -> None:
    restaurants, dishes = read_rows("restaurants.json"), read_rows("dishes.json")
    for result in run["results"]:
        result["score"] = score(result["intent"], result["turns"], restaurants, dishes)
    run["summary"] = summarise(run["results"])


def save(run: dict[str, Any], path: Path) -> None:
    path.write_text(json.dumps(run, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def print_report(run: dict[str, Any]) -> None:
    for result in run["results"]:
        verdict = "ok  " if result["score"]["success"] else "FAIL"
        problems = "; ".join(result["score"]["problems"])
        print(f"{verdict} {result['intent']['id']:>2}  {result['intent']['text'][:45]}  {problems}")
    print()
    for name, value in run["summary"].items():
        print(f"{name.replace('_', ' ')}: {value}")


# --- The run ---


def choose_intents(numbers: str | None) -> list[dict[str, Any]]:
    """`numbers` is a text such as "1,3,5". None means all of them."""
    intents = read_rows("intents.json")
    if numbers is None:
        return intents
    wanted = {int(number) for number in numbers.split(",")}
    unknown = wanted - {intent["id"] for intent in intents}
    if unknown:
        raise SystemExit(f"There is no Intent {sorted(unknown)}.")
    return [intent for intent in intents if intent["id"] in wanted]


def result_path(model: str, started: datetime, complete: bool) -> Path:
    """One file for each run, so no run overwrites another. Git ignores the partial ones."""
    name = f"{model.replace('/', '_').replace(':', '_')}_{started:%Y-%m-%d_%H%M%S}"
    return RESULTS / f"{name}{'' if complete else '_partial'}.json"


async def play_all(
    address: str, database_url: str, intents: list[dict[str, Any]], run: dict[str, Any], path: Path
) -> None:
    """Plays the Intents and fills `run["results"]`. It saves after each one, because a run costs
    money and a crash must not lose it."""
    engine = create_async_engine(database_url, pool_pre_ping=True)

    @asynccontextmanager
    async def open_session() -> AsyncIterator[AsyncSession]:
        async with AsyncSession(engine) as session:
            yield session

    places = asyncio.Semaphore(run["at_once"])

    async def play(client: httpx.AsyncClient, intent: dict[str, Any]) -> None:
        async with places:
            result = await play_intent(client, open_session, intent, run["calls_per_minute"])
        run["results"].append(result)
        run["results"].sort(key=lambda one: one["intent"]["id"])
        save(run, path)
        print(f"played Intent {intent['id']} in {len(result['turns'])} Turns")

    # The server sends something at least every 15 seconds, so a minute of silence means it is gone.
    async with httpx.AsyncClient(base_url=address, timeout=60) as client:
        # return_exceptions: one Intent that breaks does not stop the others.
        endings = await asyncio.gather(
            *(play(client, intent) for intent in intents), return_exceptions=True
        )
    await engine.dispose()
    for intent, ending in zip(intents, endings, strict=True):
        if isinstance(ending, BaseException):
            print(f"Intent {intent['id']} could not be played: {type(ending).__name__}: {ending}")
            run["not_played"].append(intent["id"])


def make_room(run: dict[str, Any], intents: list[dict[str, Any]]) -> None:
    """Takes these Intents out of a saved run, so that they can be played again. The run says so."""
    again = {intent["id"] for intent in intents}
    run["results"] = [one for one in run["results"] if one["intent"]["id"] not in again]
    run["not_played"] = [number for number in run["not_played"] if number not in again]
    run["replayed"] = sorted(again | set(run.get("replayed", [])))


def current_commit() -> str:
    """The code that was tested. "+" means that there were changes not in that commit."""
    command = ["git", "describe", "--always", "--exclude=*", "--dirty=+"]
    return subprocess.run(command, cwd=BACKEND, capture_output=True, text=True).stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Play the Intents through Genie and score them.")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--model", help="an OpenRouter model, such as anthropic/claude-haiku-5.5")
    what.add_argument("--rescore", type=Path, help="score a saved run again; calls no model")
    parser.add_argument("--intents", help="only these, such as 1,3,5; without it, all 40")
    parser.add_argument(
        "--calls-per-minute",
        type=int,
        help="for a model with a limit: play one Intent at a time, with pauses between the Turns",
    )
    parser.add_argument(
        "--into",
        type=Path,
        help="play the --intents again and put them into this saved run; only for Intents that a "
        "broken connection stopped, never for ones that the model got wrong",
    )
    options = parser.parse_args()
    if options.into and not (options.intents and options.model):
        parser.error("--into needs --model and --intents")

    if options.rescore:
        path = options.rescore.resolve()
        run = json.loads(path.read_text(encoding="utf-8"))
    else:
        database_url = EvalSettings().eval_database_url
        if not database_url:
            raise SystemExit("EVAL_DATABASE_URL is empty. Set it in apps/backend/.env.")
        print(f"Database host: {make_url(database_url).host}")

        intents = choose_intents(options.intents)
        started = datetime.now()
        path = result_path(options.model, started, complete=options.intents is None)
        run: dict[str, Any] = {
            "model": options.model,
            "started": started.isoformat(timespec="seconds"),
            "commit": current_commit(),
            "at_once": 1 if options.calls_per_minute else AT_ONCE,
            "calls_per_minute": options.calls_per_minute,
            "not_played": [],
            "results": [],
        }
        if options.into:
            path = options.into.resolve()
            run = json.loads(path.read_text(encoding="utf-8"))
            if run["model"] != options.model:
                raise SystemExit(f"That run is of {run['model']}.")
            make_room(run, intents)
        RESULTS.mkdir(exist_ok=True)
        with run_server(options.model, database_url) as address:
            asyncio.run(play_all(address, database_url, intents, run, path))
        if not run["results"]:
            raise SystemExit("No Intent could be played. See evals/server.log.")

    add_scores(run)
    save(run, path)
    print_report(run)
    print(f"\nSaved in {path}")


if __name__ == "__main__":
    main()
