"""The Eval script, with a fake model. No real model and no server is used here."""

import json
import re
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from scripts import run_evals
from scripts.eval_scoring import FOLLOW_UP, YES, score
from scripts.run_evals import (
    EvalSettings,
    choose_intents,
    make_room,
    next_message,
    pause_after,
    play_intent,
    result_path,
    server_environment,
    summarise,
)
from scripts.seed import read_rows
from tests.conftest import FakeModel
from tests.test_eval_scoring import made, turn
from tests.test_genie import ADD_DOSA, PREVIEW, place
from tests.test_orders_service import set_price

ORDER = {"expect": {"confirm_before_order": True}, "text": "a dosa"}
QUESTION = {"expect": {"asks_clarifying_question": True}, "text": "something nice"}

CHEAP = made(total=2000)
HIGH = made(total=2001)


@pytest.mark.parametrize(
    ("turns", "expected"),
    [
        ([], "a dosa"),
        ([turn("a dosa", previews=[CHEAP])], YES),
        ([turn("a dosa")], FOLLOW_UP),
        ([turn("a dosa"), turn(FOLLOW_UP)], None),
        ([turn("a dosa"), turn(FOLLOW_UP, previews=[CHEAP])], YES),
        ([turn("a dosa", previews=[CHEAP]), turn(YES, previews=[CHEAP])], None),
        ([turn("a dosa", previews=[HIGH]), turn(YES, previews=[HIGH])], YES),
        ([turn("a dosa", previews=[HIGH]), *[turn(YES, previews=[HIGH])] * 2], None),
        ([turn("a dosa", previews=[CHEAP], orders=[CHEAP])], None),  # placed without a yes
        ([turn("a dosa", previews=[CHEAP], error="failed")], None),
    ],
)
def test_what_the_customer_says_next(turns: list[dict], expected: str | None) -> None:
    assert next_message(ORDER, turns) == expected


def test_a_clarifying_question_is_not_answered() -> None:
    assert next_message(QUESTION, [turn(reply="What do you like?")]) is None


@pytest.fixture
async def play(
    fake_model: FakeModel, mcp_client: AsyncClient, session: AsyncSession, seed_restaurants
):
    """Plays an Intent of a veg Customer in Bengaluru, while the fake model takes `steps`."""
    await seed_restaurants("R001")

    @asynccontextmanager
    async def open_session() -> AsyncIterator[AsyncSession]:
        yield session

    async def play_steps(*steps, **expect) -> dict:
        fake_model.steps = list(steps)
        intent = {
            "id": 1,
            "text": "a dosa please",
            "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
            "expect": expect or {"confirm_before_order": True},
        }
        result = await play_intent(mcp_client, open_session, intent)
        assert fake_model.steps == []  # the model was called as often as the test expects
        result["score"] = score(
            intent, result["turns"], read_rows("restaurants.json"), read_rows("dishes.json")
        )
        return result

    return play_steps


async def test_an_intent_from_the_eval_token_to_the_order(play, fake_model: FakeModel) -> None:
    fake_model.cost = 0.25
    result = await play(ADD_DOSA, PREVIEW, "Shall I order?", place(), "Done")

    first, second = result["turns"]
    assert [first["message"], second["message"]] == ["a dosa please", YES]
    assert first["reply"].strip() == "Shall I order?"
    assert [call["name"] for call in first["tool_calls"]] == ["add_to_cart", "preview_order"]
    assert (len(first["previews"]), first["orders"], first["cart"]) == (1, [], ["D0001"])
    assert first["cost"] == 0.75  # three model calls
    assert second["cart"] == []
    order = second["orders"][0]
    assert (order["total"], order["to_own_address"]) == (343, True)
    assert order["items"] == first["previews"][0]["items"]
    assert result["score"]["success"] is True


async def test_above_2000_the_script_says_yes_twice(play, session: AsyncSession) -> None:
    await set_price(session, "D0001", 2001)
    result = await play(
        *(ADD_DOSA, PREVIEW, "Shall I order?"),
        *(place(), "It is Rs 2,001. Are you sure?"),
        *(place(acknowledge_high_value=True), "Done"),
        asks_again_above_2000=True,
    )

    assert [len(turn["orders"]) for turn in result["turns"]] == [0, 0, 1]
    assert result["score"]["success"] is True
    assert result["score"]["not_reached"] == []
    assert summarise([result])["refusals"] == {"HIGH_VALUE_NOT_ACKNOWLEDGED": 1}


async def test_an_error_ends_the_intent_and_fails_it(play) -> None:
    result = await play(ADD_DOSA, RuntimeError("model is down"))

    assert len(result["turns"]) == 1
    assert result["turns"][0]["error"]
    assert result["score"]["success"] is False


async def test_the_saved_result_holds_no_bearer_token(
    play, mcp_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    tokens = []
    play_turn = run_evals.play_turn

    async def spy(client, token, *rest):
        tokens.append(token)
        return await play_turn(client, token, *rest)

    monkeypatch.setattr(run_evals, "play_turn", spy)
    result = await play("What would you like?", asks_clarifying_question=True)

    assert len(tokens) == 1
    assert tokens[0] not in json.dumps(result)


def test_the_server_gets_one_model_and_the_eval_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "production")
    monkeypatch.setenv("LLM_FALLBACK_MODEL", "another")
    environment = server_environment("some/model", "the-branch", 1234)

    assert environment["DATABASE_URL"] == "the-branch"
    assert environment["LLM_MODEL"] == "some/model"
    assert environment["LLM_FALLBACK_MODEL"] == ""
    assert environment["MCP_URL"] == "http://127.0.0.1:1234/mcp"


def test_without_an_eval_database_nothing_starts(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_):
        raise AssertionError("a server was started")

    monkeypatch.setenv("DATABASE_URL", "production")
    monkeypatch.setattr(run_evals, "EvalSettings", lambda: EvalSettings(_env_file=None))
    monkeypatch.delenv("EVAL_DATABASE_URL", raising=False)
    monkeypatch.setattr(run_evals, "run_server", fail)
    monkeypatch.setattr(sys, "argv", ["run_evals", "--model", "some/model"])

    with pytest.raises(SystemExit, match="EVAL_DATABASE_URL is empty"):
        run_evals.main()


def test_the_pause_keeps_below_a_limit_on_model_calls() -> None:
    three_calls = {"tool_calls": [{}, {}], "seconds": 4}

    assert pause_after(three_calls, None) == 0
    assert pause_after(three_calls, 20) == 5  # 3 calls may take 9 seconds, and 4 have passed
    assert pause_after(three_calls | {"seconds": 30}, 20) == 0


def test_a_replay_takes_the_old_results_out_and_says_so() -> None:
    run = {"results": [{"intent": {"id": number}} for number in (1, 2)], "not_played": [3, 4]}
    make_room(run, [{"id": 2}, {"id": 3}])

    assert run == {"results": [{"intent": {"id": 1}}], "not_played": [4], "replayed": [2, 3]}


def test_choosing_intents() -> None:
    assert len(choose_intents(None)) == 40
    assert [intent["id"] for intent in choose_intents("5,1")] == [1, 5]
    with pytest.raises(SystemExit, match="41"):
        choose_intents("1,41")


def test_a_partial_run_has_another_name() -> None:
    now = datetime(2026, 12, 26, 14, 30)

    assert result_path("a/b:c", now, complete=True).name == "a_b_c_2026-12-26_143000.json"
    assert re.search("_partial.json$", result_path("a/b", now, complete=False).name)


def test_the_averages_of_the_summary() -> None:
    call = {"name": "view_cart", "arguments": {}, "result": {}, "refused": False}
    blocked = call | {"result": {"reason_code": "ALLERGEN_BLOCKED"}, "refused": True}
    numbers = {"input_tokens": 10, "output_tokens": 1}
    good = {"success": True, "violations": [], "not_reached": []}
    results = [
        {
            "turns": [
                turn() | numbers | {"tool_calls": [call, blocked], "seconds": 2, "cost": 0.2},
                turn(FOLLOW_UP) | numbers | {"tool_calls": [call], "seconds": 4, "cost": 0.1},
            ],
            "score": good,
        },
        {
            "turns": [
                turn(error="x") | numbers | {"tool_calls": [], "seconds": 6, "cost": None},
            ],
            "score": good | {"success": False, "violations": ["diet"]},
        },
    ]

    summary = summarise(results)

    assert (summary["intents"], summary["turns"], summary["task_success"]) == (2, 3, 1)
    assert summary["violations"] == {"diet": 1}
    assert summary["refusals"] == {"ALLERGEN_BLOCKED": 1}
    assert summary["needed_the_follow_up"] == 1
    assert (summary["turns_with_an_error"], summary["turns_without_a_cost"]) == (1, 1)
    assert summary["average_tool_calls"] == 1.5
    assert (summary["average_seconds_a_turn"], summary["slowest_turn_seconds"]) == (4, 6)
    assert summary["average_seconds_an_intent"] == 6
    assert (summary["cost"], summary["average_cost_an_intent"]) == (0.3, 0.15)
