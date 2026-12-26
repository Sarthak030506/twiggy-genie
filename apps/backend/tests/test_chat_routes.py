"""Chatting over HTTP, with a fake model. The Turns themselves are tested in test_genie.py."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.chat import running
from app.main import app
from app.models import BearerToken, Conversation
from tests.conftest import FakeModel, use
from tests.test_auth_routes import sign_up
from tests.test_genie import ADD_DOSA, assert_only_finished_pairs
from tests.test_genie import place as place_step
from tests.test_orders_service import count, move_order


@pytest.fixture
async def client(fake_model: FakeModel, mcp_client: AsyncClient) -> AsyncIterator[AsyncClient]:
    """`fake_model` sets up everything that a Turn needs."""
    yield mcp_client
    assert running == set()  # after every test: no Conversation stays locked


async def post(client: AsyncClient, headers: dict, message: str = "hello", **body) -> Response:
    return await client.post("/api/chat", headers=headers, json={"message": message} | body)


async def read(client: AsyncClient, headers: dict, conversation_id: str) -> Response:
    return await client.get(f"/api/conversations/{conversation_id}", headers=headers)


async def read_list(client: AsyncClient, headers: dict) -> Response:
    return await client.get("/api/conversations", headers=headers)


def events_in(text: str) -> list[dict]:
    """The events of a stream, each as {"type": ..., and its data}."""
    events = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append({"type": fields["event"]} | json.loads(fields["data"]))
    return events


async def chat(client: AsyncClient, headers: dict, message: str, **body) -> list[dict]:
    response = await post(client, headers, message, **body)
    assert response.status_code == 200
    return events_in(response.text)


async def test_a_new_conversation_starts_and_its_id_continues_it(
    client: AsyncClient, fake_model: FakeModel
) -> None:
    headers = await sign_up(client)
    fake_model.steps = ["Hi there", "Yes, you said hello"]

    first = await post(client, headers, "hello")

    assert first.status_code == 200
    assert first.headers["Content-Type"].startswith("text/event-stream")
    assert first.headers["Cache-Control"] == "no-cache"
    assert first.headers["X-Accel-Buffering"] == "no"
    events = events_in(first.text)
    assert [event["type"] for event in events] == ["conversation", "text", "text", "done"]
    conversation_id = events[0]["conversation_id"]

    events = await chat(client, headers, "did I?", conversation_id=conversation_id)
    assert events[0]["conversation_id"] == conversation_id
    roles = [message["role"] for message in fake_model.requests[-1]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer made-up"}])
async def test_a_missing_or_unknown_token_gives_401(
    client: AsyncClient, session: AsyncSession, header: dict
) -> None:
    response = await post(client, header)

    assert response.status_code == 401
    assert response.json() == {"detail": "Missing, unknown or expired Bearer Token"}
    assert (await read(client, header, str(uuid.uuid4()))).status_code == 401
    assert (await read_list(client, header)).status_code == 401
    assert await count(session, Conversation) == 0


async def test_an_expired_token_gives_401(client: AsyncClient, session: AsyncSession) -> None:
    headers = await sign_up(client)
    await session.execute(
        update(BearerToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await session.commit()

    assert (await post(client, headers)).status_code == 401


async def test_a_conversation_that_is_not_yours_gives_404(
    client: AsyncClient, fake_model: FakeModel
) -> None:
    asha = await sign_up(client)
    ravi = await sign_up(client, email="ravi@example.com")
    fake_model.steps = ["Hi"]
    ashas_id = (await chat(client, asha, "hello"))[0]["conversation_id"]

    for conversation_id in (ashas_id, str(uuid.uuid4()), "fake", "\x00"):
        response = await post(client, ravi, conversation_id=conversation_id)
        assert response.status_code == 404
        assert response.json() == {"detail": "There is no such Conversation"}
    for conversation_id in (ashas_id, str(uuid.uuid4()), "fake", "%00"):
        assert (await read(client, ravi, conversation_id)).status_code == 404

    assert len(fake_model.requests) == 1  # only Asha's
    assert len((await read(client, asha, ashas_id)).json()["messages"]) == 2


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"message": ""},
        {"message": "   "},
        {"message": None},
        {"message": "a\x00b"},
        {"message": "hello", "conversation": "x"},
        {"message": "hello", "customer_id": str(uuid.uuid4())},
        {"message": "hello", "address": "221B Baker Street"},
    ],
)
async def test_a_bad_body_gives_422_and_starts_nothing(
    client: AsyncClient, session: AsyncSession, body: dict
) -> None:
    response = await client.post("/api/chat", headers=await sign_up(client), json=body)

    assert response.status_code == 422
    assert await count(session, Conversation) == 0


async def test_one_conversation_runs_one_turn_at_a_time(
    client: AsyncClient, fake_model: FakeModel
) -> None:
    headers = await sign_up(client)
    fake_model.steps = ["Hi"]
    conversation_id = (await chat(client, headers, "hello"))[0]["conversation_id"]
    go_on = asyncio.Event()

    async def slow_answer() -> AsyncIterator[str]:
        yield "One moment"
        await go_on.wait()

    fake_model.steps = [slow_answer(), "Hi from the other one"]
    first = asyncio.create_task(chat(client, headers, "one", conversation_id=conversation_id))
    async with asyncio.timeout(20):
        while len(fake_model.requests) < 2:
            await asyncio.sleep(0.01)

        # In capitals it is still the same Conversation.
        for same_id in (conversation_id, conversation_id.upper()):
            second = await post(client, headers, "two", conversation_id=same_id)
            assert second.status_code == 409
            assert second.json() == {"detail": "Genie is still answering your last message"}
        # Another Conversation of the same Customer is not held up.
        assert (await chat(client, headers, "hello"))[-1]["type"] == "done"

        go_on.set()
        assert (await first)[-1]["type"] == "done"

    fake_model.steps = ["Hi again"]
    events = await chat(client, headers, "three", conversation_id=conversation_id)
    assert events[-1]["type"] == "done"


async def test_after_an_error_the_next_message_works(
    client: AsyncClient, fake_model: FakeModel, caplog: pytest.LogCaptureFixture
) -> None:
    headers = await sign_up(client)
    fake_model.steps = [RuntimeError("down")]
    events = await chat(client, headers, "hello")
    assert [event["type"] for event in events] == ["conversation", "error"]

    fake_model.steps = ["Hi"]
    events = await chat(client, headers, "hello", conversation_id=events[0]["conversation_id"])
    assert events[-1]["type"] == "done"


async def stream(
    headers: dict,
    on_piece: Callable[[str], None],
    gone: asyncio.Event,
    method: str = "POST",
    path: str = "/api/chat",
) -> None:
    """Calls the app without httpx, which would wait for the whole answer. `on_piece` gets each
    piece as it is sent. Once `gone` is set, the app is told that the caller has left."""
    body = json.dumps({"message": "a dosa please"}).encode()
    requests = [{"type": "http.request", "body": body, "more_body": False}]

    async def receive() -> dict:
        if requests:
            return requests.pop()
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        on_piece(message.get("body", b"").decode())

    sent_headers = {"host": "localhost", "content-type": "application/json"} | headers
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},  # what uvicorn says
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(k.lower().encode(), v.encode()) for k, v in sent_headers.items()],
        "client": ("127.0.0.1", 1),
        "server": ("localhost", 80),
    }
    async with asyncio.timeout(20):
        await app(scope, receive, send)


async def test_each_piece_is_sent_before_the_model_has_finished(
    client: AsyncClient, fake_model: FakeModel
) -> None:
    headers = await sign_up(client)
    first_piece_arrived = asyncio.Event()

    async def answer() -> AsyncIterator[str]:
        yield "One"
        async with asyncio.timeout(5):  # a stream held back until the end would fail here
            await first_piece_arrived.wait()
        yield "dosa"

    fake_model.steps = [answer()]
    pieces = []

    def on_piece(piece: str) -> None:
        pieces.append(piece)
        if '"One"' in piece:
            first_piece_arrived.set()

    await stream(headers, on_piece, gone=asyncio.Event())

    texts = [event["text"] for event in events_in("".join(pieces)) if event["type"] == "text"]
    assert texts == ["One", "dosa"]


@pytest.mark.parametrize("last_event", ["conversation", "tool_call", "tool_result", "text"])
async def test_after_a_dropped_connection_the_next_message_works(
    client: AsyncClient, fake_model: FakeModel, seed_restaurants, last_event: str
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)

    async def endless_answer() -> AsyncIterator[str]:
        while True:
            yield "and "
            await asyncio.sleep(0.01)

    fake_model.steps = [ADD_DOSA, endless_answer()]
    gone = asyncio.Event()
    pieces = []

    def on_piece(piece: str) -> None:
        pieces.append(piece)
        if f"event: {last_event}\n" in piece:
            gone.set()

    await stream(headers, on_piece, gone)

    assert running == set()
    conversation_id = events_in("".join(pieces))[0]["conversation_id"]
    fake_model.steps = ["Hi again"]
    events = await chat(client, headers, "hello?", conversation_id=conversation_id)
    assert events[-1]["type"] == "done"
    messages = (await read(client, headers, conversation_id)).json()["messages"]
    assert_only_finished_pairs(
        [
            {
                "type": {
                    "tool_call": "function_call",
                    "tool_result": "function_call_output",
                }.get(message["type"]),
                "call_id": message.get("call_id"),
            }
            for message in messages
        ]
    )


async def test_reading_a_conversation_gives_everything_but_the_prompt(
    client: AsyncClient, fake_model: FakeModel, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    fake_model.steps = [ADD_DOSA, use("add_to_cart", "{bad"), "Added one dosa"]
    events = await chat(client, headers, "a dosa please")
    conversation_id = events[0]["conversation_id"]

    response = await read(client, headers, conversation_id)

    assert response.status_code == 200
    body = response.json()
    assert body["conversation_id"] == conversation_id
    # The Tool calls and results look exactly as they did in the stream.
    assert body["messages"] == [
        {"type": "customer_message", "text": "a dosa please"},
        *events[1:5],
        {"type": "text", "text": "Added one dosa "},
    ]
    assert events[2]["result"]["total"] == 343
    assert "You are Genie" not in response.text


async def test_an_order_placed_in_the_chat_brings_its_updates(
    client: AsyncClient, fake_model: FakeModel, session: AsyncSession, seed_restaurants
) -> None:
    await seed_restaurants("R001")
    headers = await sign_up(client)
    fake_model.steps = [ADD_DOSA, use("preview_order"), "Shall I?", place_step(), "Placed"]
    conversation_id = (await chat(client, headers, "a dosa"))[0]["conversation_id"]
    events = await chat(client, headers, "yes", conversation_id=conversation_id)
    [order_id] = [event["result"]["order_id"] for event in events if event["type"] == "tool_result"]
    await move_order(session, order_id, 15)

    messages = (await read(client, headers, conversation_id)).json()["messages"]

    [update] = [message for message in messages if message["type"] == "order_update"]
    assert datetime.fromisoformat(update.pop("at")).tzinfo is not None
    assert update == {
        "type": "order_update",
        "order_id": order_id,
        "restaurant_name": "Chaat Hub 1",
        "status": "ACCEPTED",
    }


async def test_each_customer_lists_and_opens_only_their_own_conversations(
    client: AsyncClient, fake_model: FakeModel
) -> None:
    asha = await sign_up(client)
    ravi = await sign_up(client, email="ravi@example.com")
    fake_model.steps = ["Hi", "Hi", "Hi", "Hi again"]
    first_id = (await chat(client, asha, "a dosa"))[0]["conversation_id"]
    await chat(client, asha, "a biryani")
    await chat(client, ravi, "a thali")
    await chat(client, asha, "with chutney", conversation_id=first_id)

    response = await read_list(client, asha)

    assert response.status_code == 200
    listed = response.json()
    assert [found["first_message"] for found in listed] == ["a dosa", "a biryani"]
    assert listed[0].keys() == {"conversation_id", "first_message", "last_message_at"}
    assert datetime.fromisoformat(listed[0]["last_message_at"]).tzinfo is not None
    opened = (await read(client, asha, listed[0]["conversation_id"])).json()["messages"]
    assert [item["text"].strip() for item in opened] == ["a dosa", "Hi", "with chutney", "Hi again"]

    assert [found["first_message"] for found in (await read_list(client, ravi)).json()] == [
        "a thali"
    ]


async def test_a_new_customer_lists_no_conversations(client: AsyncClient) -> None:
    response = await read_list(client, await sign_up(client))

    assert response.status_code == 200
    assert response.json() == []
