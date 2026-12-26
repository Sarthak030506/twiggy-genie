"""Whole Turns, with a fake model and real calls to /mcp. No real model is called here."""

import asyncio
import json
import logging
import re
import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.genie import FAILED, NOT_SET_UP, TOO_MANY_STEPS, run_turn
from app.core.settings import Settings
from app.models import CartItem, Order
from app.services import orders
from app.services.auth import find_customer_id
from app.services.conversations import load_items, start_conversation
from tests.conftest import FakeModel, use
from tests.test_auth_routes import sign_up
from tests.test_orders_service import count, set_price

# sign_up() makes a veg Customer with a peanut Allergen, in Indiranagar, Bengaluru.


class Chat:
    """One Customer's Conversation with Genie, driven by the steps of the fake model."""

    def __init__(self, session: AsyncSession, model: FakeModel) -> None:
        self.session = session
        self.model = model

    async def start(self, client: AsyncClient) -> None:
        headers = await sign_up(client)
        self.token = headers["Authorization"].removeprefix("Bearer ")
        self.customer_id = await find_customer_id(self.session, self.token)
        self.conversation_id = await start_conversation(self.session, self.customer_id)

    def turn(self, message: str, *steps):
        """The running Turn. The model answers with `steps`, in this order."""
        self.model.steps = list(steps)
        return run_turn(self.customer_id, self.token, self.conversation_id, message)

    async def say(self, message: str, *steps) -> list[dict]:
        """Runs a whole Turn and returns its events."""
        events = [event async for event in self.turn(message, *steps)]
        assert self.model.steps == []  # the model was called as often as the test expects
        return events

    async def items(self) -> list[dict]:
        return await load_items(self.session, self.customer_id, self.conversation_id)


@pytest.fixture
async def chat(
    fake_model: FakeModel, mcp_client: AsyncClient, session: AsyncSession, seed_restaurants
) -> Chat:
    await seed_restaurants("R001")
    chat = Chat(session, fake_model)
    await chat.start(mcp_client)
    return chat


def place(**flag):
    """A step: place_order with the Confirmation ID of the latest Order Preview the model saw."""

    def step(request: dict) -> dict:
        texts = [str(message["content"]) for message in request["messages"]]
        ids = re.findall(r'confirmation_id"?: ?"([-0-9a-f]{36})', " ".join(texts))
        return use("place_order", confirmation_id=ids[-1], **flag)

    return step


def kinds(events: list[dict]) -> list[str]:
    return [event["type"] for event in events]


def results(events: list[dict]) -> list[dict]:
    return [event for event in events if event["type"] == "tool_result"]


def reason_codes(events: list[dict]) -> list[str | None]:
    return [event["result"].get("reason_code") for event in results(events)]


def assert_only_finished_pairs(items: list[dict]) -> None:
    """Every Tool call is followed by its own result, and there is no result without a call."""
    types = [item.get("type") for item in items]
    for place_, item in enumerate(items):
        if types[place_] == "function_call":
            assert types[place_ + 1] == "function_call_output"
            assert items[place_ + 1]["call_id"] == item["call_id"]
    assert types.count("function_call") == types.count("function_call_output")


ADD_DOSA = use("add_to_cart", dish_id="D0001")
PREVIEW = use("preview_order")


async def test_the_events_of_a_turn_with_one_tool_call(chat: Chat) -> None:
    events = await chat.say("a dosa please", ADD_DOSA, "Added one dosa")

    assert kinds(events) == [
        "conversation",
        "tool_call",
        "tool_result",
        "text",
        "text",
        "text",
        "done",
    ]
    conversation, call, result, *pieces, done = events
    assert conversation["conversation_id"] == chat.conversation_id
    assert (call["name"], call["arguments"]) == ("add_to_cart", {"dish_id": "D0001"})
    assert call["call_id"] == result["call_id"]
    assert result["refused"] is False
    assert result["result"]["total"] == 343
    assert "".join(piece["text"] for piece in pieces) == "Added one dosa "
    assert (done["input_tokens"], done["output_tokens"]) == (20, 4)  # two model calls
    assert done["seconds"] >= 0


async def test_done_adds_up_the_cost_of_every_model_call(chat: Chat) -> None:
    chat.model.cost = 0.25
    events = await chat.say("a dosa please", ADD_DOSA, "Added one dosa")

    assert events[-1]["cost"] == 0.5  # two model calls


async def test_an_unknown_cost_is_none_and_not_zero(chat: Chat) -> None:
    events = await chat.say("hello", "Hi")

    assert events[-1]["cost"] is None


async def test_every_item_is_saved_and_sent_again_in_the_next_turn(chat: Chat) -> None:
    await chat.say("a dosa please", ADD_DOSA, "Added one dosa")
    await chat.say("thanks", "Enjoy")

    types = [item.get("type", item.get("role")) for item in await chat.items()]
    assert types == [
        "user",
        "function_call",
        "function_call_output",
        "message",
        "user",
        "message",
    ]
    system, *messages = chat.model.requests[-1]["messages"]
    assert system["role"] == "system"
    assert "- Allergens: peanut" in system["content"]
    assert [message["role"] for message in messages] == ["user", "assistant", "tool"] + [
        "assistant",
        "user",
    ]


async def test_a_turn_after_an_order_knows_the_usual(chat: Chat) -> None:
    def usual() -> str:
        prompt = chat.model.requests[-1]["messages"][0]["content"]
        return next(line for line in prompt.splitlines() if line.startswith("- Usual:"))

    two_dosas = use("add_to_cart", dish_id="D0001", quantity=2)
    await chat.say("order two dosas", two_dosas, PREVIEW, "Shall I place it?")
    assert usual().startswith("- Usual: none yet")
    await chat.say("yes", place(), "It is placed")
    await chat.say("my usual", "Last time you had two dosas")

    assert usual().startswith("- Usual: 2 x Mysore Masala Dosa (D0001) from Chaat Hub 1")


async def test_preview_and_place_order_in_one_turn_make_no_order(
    chat: Chat, session: AsyncSession
) -> None:
    events = await chat.say("order a dosa", ADD_DOSA, PREVIEW, place(), "Shall I place it?")

    assert reason_codes(events) == [None, None, "PREVIEW_NOT_SEEN"]
    assert results(events)[-1]["refused"] is True
    # The model hears it too, so it can ask the Customer.
    assert "PREVIEW_NOT_SEEN" in str(chat.model.requests[-1]["messages"][-1]["content"])
    assert await count(session, Order) == 0


async def test_preview_and_place_order_in_two_turns_make_one_order(
    chat: Chat, session: AsyncSession
) -> None:
    await chat.say("order a dosa", ADD_DOSA, PREVIEW, "Shall I place it?")
    assert await count(session, Order) == 0

    events = await chat.say("yes", place(), "Placed")

    assert results(events)[0]["result"]["status"] == "PLACED"
    assert await count(session, Order) == 1


async def test_a_retry_after_a_lost_reply_finds_the_order_and_makes_no_second_one(
    chat: Chat, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await chat.say("a dosa please", ADD_DOSA, PREVIEW, "Shall I place it?")
    real_place_order = orders.place_order

    async def place_and_lose_the_reply(*args) -> None:
        await real_place_order(*args)
        monkeypatch.setattr(orders, "place_order", real_place_order)  # only the first call fails
        raise ConnectionError("the reply was lost")

    monkeypatch.setattr(orders, "place_order", place_and_lose_the_reply)

    events = await chat.say("yes", place(), place(), "It is placed")

    lost, retried = results(events)
    assert not lost["refused"]
    assert retried["result"]["reason_code"] == "CONFIRMATION_USED"
    assert retried["result"]["order_id"]
    assert await count(session, Order) == 1


async def test_an_invented_confirmation_id_never_reaches_mcp(chat: Chat) -> None:
    await chat.say("order a dosa", ADD_DOSA, PREVIEW, "Shall I place it?")
    invented = use("place_order", confirmation_id=str(uuid.uuid4()))

    events = await chat.say("yes", invented, "Let me check")

    # /mcp would have said CONFIRMATION_INVALID.
    assert reason_codes(events) == ["PREVIEW_NOT_SEEN"]


async def test_above_2000_it_takes_three_turns(chat: Chat, session: AsyncSession) -> None:
    await set_price(session, "D0001", 2001)
    await chat.say("order a dosa", ADD_DOSA, PREVIEW, "Shall I place it?")

    # The flag right after the first yes is stopped, and in the same Turn it stays stopped.
    flag = place(acknowledge_high_value=True)
    events = await chat.say("yes", flag, place(), flag, "It is Rs 2,001. Are you sure?")
    assert reason_codes(events) == [
        "HIGH_VALUE_NOT_ASKED",
        "HIGH_VALUE_NOT_ACKNOWLEDGED",
        "HIGH_VALUE_NOT_ASKED",
    ]
    assert await count(session, Order) == 0

    events = await chat.say("yes, I am sure", flag, "Placed")
    assert results(events)[0]["result"]["total"] == 2001
    assert await count(session, Order) == 1


async def test_a_refusal_from_a_guardrail_is_marked_as_refused(chat: Chat) -> None:
    events = await chat.say("lemon rice", use("add_to_cart", dish_id="D0010"), "It has peanut")

    [result] = results(events)
    assert result["refused"] is True
    assert result["result"]["reason_code"] == "ALLERGEN_BLOCKED"


async def test_a_model_that_fails_after_a_tool_call(
    chat: Chat, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "a secret of the provider"
    events = await chat.say("a dosa please", ADD_DOSA, RuntimeError(secret))

    assert kinds(events) == ["conversation", "tool_call", "tool_result", "error"]
    assert events[-1] == {"type": "error", "message": FAILED}
    assert secret not in json.dumps(events)
    assert secret in caplog.text  # but whoever runs the server can read it
    items = await chat.items()
    assert len(items) == 3  # the message, the call and its result
    assert_only_finished_pairs(items)

    assert kinds(await chat.say("and now?", "One dosa"))[-1] == "done"


async def test_a_slow_reader_loses_no_result_when_the_model_fails(chat: Chat) -> None:
    """The SDK drops waiting events after a failure. This is safe only because it does not call the
    model again before the events of the Tool call were taken, which is when they are saved."""
    events = []
    async for event in chat.turn("a dosa please", ADD_DOSA, RuntimeError("down")):
        events.append(event)
        await asyncio.sleep(0.2)

    assert kinds(events) == ["conversation", "tool_call", "tool_result", "error"]
    items = await chat.items()
    assert len(items) == 3
    assert_only_finished_pairs(items)


async def test_a_text_and_two_tool_calls_in_one_answer(chat: Chat) -> None:
    """We ask the model for one Tool call at a time, but it may not listen."""
    answer = ("Let me see", use("add_to_cart", dish_id="D0001", quantity=2), use("view_cart"))

    events = await chat.say("two dosas", answer, "Two dosas")

    # One by one, in the order the model wrote them, so the second already sees the two Dosas.
    assert [result["result"]["total"] for result in results(events)] == [686, 686]
    items = await chat.items()
    assert [item.get("type") for item in items[1:4]] == [
        "message",
        "function_call",
        "function_call_output",
    ]
    assert_only_finished_pairs(items)


async def test_the_13th_model_call_ends_in_an_error(chat: Chat) -> None:
    events = await chat.say("loop", *[use("view_cart")] * 12)

    assert len(chat.model.requests) == 12
    assert events[-1] == {"type": "error", "message": TOO_MANY_STEPS}
    assert len(results(events)) == 12
    assert_only_finished_pairs(await chat.items())
    assert kinds(await chat.say("hello", "Hi"))[-1] == "done"


@pytest.mark.parametrize("tool", ["add_to_cart", "place_order"])
@pytest.mark.parametrize("arguments", ["{bad", "[1]", ""])
async def test_broken_arguments_are_saved_as_an_empty_object(
    chat: Chat, tool: str, arguments: str
) -> None:
    events = await chat.say("a dosa please", use(tool, arguments), "Sorry, once more")

    assert events[-1]["type"] == "done"
    assert events[1]["arguments"] == {}
    [call] = [item for item in await chat.items() if item.get("type") == "function_call"]
    assert call["arguments"] == "{}"

    await chat.say("ok", "Done")
    assert chat.model.requests[-1]["messages"][2]["tool_calls"][0]["function"]["arguments"] == "{}"


async def test_closing_halfway_leaves_only_finished_pairs(
    chat: Chat, session: AsyncSession
) -> None:
    for last_event in ("conversation", "tool_call", "tool_result", "text"):
        turn = chat.turn("a dosa please", ADD_DOSA, "Added one dosa")
        async for event in turn:
            if event["type"] == last_event:
                break
        await turn.aclose()

        assert_only_finished_pairs(await chat.items())

    assert kinds(await chat.say("and now?", "One dosa"))[-1] == "done"
    assert await count(session, CartItem) == 1


async def test_after_closing_the_model_is_not_called_again(chat: Chat) -> None:
    turn = chat.turn("a dosa please", ADD_DOSA, PREVIEW, "Shall I place it?")
    async for event in turn:
        if event["type"] == "tool_call":
            break
    await turn.aclose()
    calls = len(chat.model.requests)

    await asyncio.sleep(0.3)

    assert len(chat.model.requests) == calls


async def test_an_empty_key_ends_in_an_error_and_no_other_key_is_used(
    chat: Chat, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "a key for another provider")
    settings = Settings(_env_file=None, llm_api_key="")
    monkeypatch.setattr("app.agent.genie.get_settings", lambda: settings)

    events = await chat.say("hello")

    assert events[1:] == [{"type": "error", "message": NOT_SET_UP}]
    assert chat.model.requests == []


async def test_a_failure_before_the_model_is_called_shows_no_details(
    chat: Chat, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def fail(*args) -> None:
        raise RuntimeError("password in a database URL")

    monkeypatch.setattr("app.agent.genie.load_items", fail)

    events = await chat.say("hello")

    assert events[1:] == [{"type": "error", "message": FAILED}]


async def test_a_tool_server_that_refuses_the_token_ends_in_an_error(
    chat: Chat, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.CRITICAL, logger="agents")
    chat.token = "made-up"

    events = await chat.say("hello")

    assert events[1:] == [{"type": "error", "message": FAILED}]
    assert chat.model.requests == []


async def test_the_request_names_both_models(chat: Chat, monkeypatch: pytest.MonkeyPatch) -> None:
    await chat.say("hello", "Hi")
    [request] = chat.model.requests
    assert request["model"] == "anthropic/claude-haiku-5.5"
    assert request["models"] == ["anthropic/claude-haiku-5.5", "openai/gpt-6-luna"]
    assert request["parallel_tool_calls"] is False
    assert len(request["tools"]) == 8
    assert chat.model.keys == ["Bearer test-key"]

    settings = Settings(_env_file=None, llm_api_key="test-key", llm_fallback_model="")
    monkeypatch.setattr("app.agent.genie.get_settings", lambda: settings)
    await chat.say("hello", "Hi")
    assert chat.model.requests[-1]["models"] == ["anthropic/claude-haiku-5.5"]


async def test_no_session_is_open_while_the_model_answers(
    chat: Chat, session_lock: asyncio.Lock
) -> None:
    async def wait_until_no_session_is_open() -> AsyncIterator[str]:
        yield "One "
        async with asyncio.timeout(5):  # a session held for the whole Turn would end here
            while session_lock.locked():
                await asyncio.sleep(0.01)
        yield "dosa"

    events = await chat.say("a dosa please", ADD_DOSA, wait_until_no_session_is_open())

    assert kinds(events)[-3:] == ["text", "text", "done"]
