"""A throwaway Postgres for the test run. It never reads DATABASE_URL, so it cannot touch Neon."""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
import httpx2
import pixeltable_pgserver
import pytest
from agents import AsyncOpenAI
from agents.mcp import MCPServerStreamableHttp
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.database import get_session
from app.core.rate_limit import eval_token_limit
from app.core.settings import Settings
from app.main import app
from scripts.seed import read_rows, seed

ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    # anyio runs the async tests. Session scope keeps one event loop for the whole run, because an
    # asyncpg connection only works on the loop that opened it.
    return "asyncio"


def apply_migration(connection: Connection) -> None:
    config = Config(ALEMBIC_INI)
    config.attributes["connection"] = connection  # alembic/env.py uses this one
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
async def engine(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[AsyncEngine]:
    # "delete" stops the server and removes its files on cleanup.
    server = pixeltable_pgserver.get_server(
        tmp_path_factory.mktemp("postgres"), cleanup_mode="delete"
    )
    engine = create_async_engine(server.get_uri(driver="asyncpg"))
    # The tables come from the migration, so the file that runs on Neon is the one under test.
    async with engine.begin() as connection:
        await connection.run_sync(apply_migration)
    yield engine
    await engine.dispose()
    server.cleanup()


@asynccontextmanager
async def undone_session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """A session whose commits are undone when the block ends."""
    async with engine.connect() as connection:
        outer = await connection.begin()
        # With create_savepoint, commit() and rollback() inside the session only reach a savepoint.
        # The outer transaction stays open, so rolling it back undoes everything.
        async with AsyncSession(
            connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as session:
            yield session
        await outer.rollback()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with undone_session(engine) as session:
        yield session


@pytest.fixture
def seed_restaurants(session: AsyncSession) -> Callable[..., Awaitable[None]]:
    """Call it with Restaurant ids. It saves those Restaurants, unchanged, with all their Dishes."""

    async def seed_chosen(*ids: str) -> None:
        restaurants = [row for row in read_rows("restaurants.json") if row["id"] in ids]
        dishes = [row for row in read_rows("dishes.json") if row["restaurant_id"] in ids]
        await seed(session, restaurants, dishes)

    return seed_chosen


@pytest.fixture
async def client(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    """Calls the app directly, with no server. Every request uses the test's own session."""

    @asynccontextmanager
    async def open_test_session() -> AsyncIterator[AsyncSession]:
        with anyio.CancelScope(shield=True):  # see open_locked_session below
            yield session

    app.dependency_overrides[get_session] = lambda: session
    # The stream of an Order opens its own sessions.
    for place in ("app.core.auth", "app.api.routes.orders", "app.services.orders"):
        monkeypatch.setattr(f"{place}.open_session", open_test_session)
    eval_token_limit.calls.clear()  # every test has the same IP, so they would share one count
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture(scope="session")
async def started_app() -> AsyncIterator[FastAPI]:
    """httpx never starts the app, and /mcp needs that. Once, because a second start fails."""
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
def mcp_client(
    client: AsyncClient,
    session: AsyncSession,
    started_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncClient:
    """`client`, which can now also call /mcp. The Tools use the test's own session too."""

    @asynccontextmanager
    async def open_test_session() -> AsyncIterator[AsyncSession]:
        yield session

    # Each file that imported the function has its own name for it, so both are replaced.
    monkeypatch.setattr("app.mcp.server.open_session", open_test_session)
    monkeypatch.setattr("app.mcp.tools.open_session", open_test_session)
    client.base_url = "http://localhost"  # /mcp refuses the name "test"
    return client


class FakeModel:
    """Stands in for OpenRouter. It answers over HTTP, so the SDK's own code is tested with it.

    `steps` holds one answer for each model call: a text, a call made with `use()`, a tuple with
    several of these, an exception, or a function that takes the request and returns one of these.
    """

    def __init__(self) -> None:
        self.steps: list = []
        self.requests: list[dict] = []  # the body of every model call
        self.keys: list[str] = []  # the API key of every model call
        self.cost: float | None = None  # what every model call says it cost

    async def answer(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        self.keys.append(request.headers["Authorization"])
        step = self.steps.pop(0)
        if callable(step):
            step = step(body)
        if isinstance(step, Exception):
            return httpx2.Response(500, json={"error": {"message": str(step)}})
        return httpx2.Response(
            200, headers={"Content-Type": "text/event-stream"}, content=self.write(step)
        )

    async def write(self, step: str | dict | tuple | AsyncIterator[str]) -> AsyncIterator[bytes]:
        calls = 0
        for part in step if isinstance(step, tuple) else (step,):
            if isinstance(part, dict):
                call = {"index": calls, "id": f"call_{len(self.requests)}_{calls}"}
                yield self.chunk({"tool_calls": [call | {"type": "function", "function": part}]})
                calls += 1
            elif isinstance(part, str):
                for word in part.split(" "):  # one piece for each word
                    yield self.chunk({"content": word + " "})
            else:
                async for piece in part:
                    yield self.chunk({"content": piece})
        yield self.chunk({}, finish_reason="tool_calls" if calls else "stop")
        yield b"data: [DONE]\n\n"

    def chunk(self, delta: dict, finish_reason: str | None = None) -> bytes:
        body = {
            "id": "answer",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "fake",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }
        if finish_reason:
            body["usage"] = {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}
            if self.cost is not None:
                body["usage"]["cost"] = self.cost  # OpenRouter's own field
        return f"data: {json.dumps(body)}\n\n".encode()


def use(name: str, arguments: str | None = None, **fields) -> dict:
    """A step in which the model calls a Tool. `arguments` replaces the JSON of `fields`."""
    return {"name": name, "arguments": json.dumps(fields) if arguments is None else arguments}


@pytest.fixture
def session_lock() -> asyncio.Lock:
    """Locked while a session that Genie, /mcp or the chat route opened is in use."""
    return asyncio.Lock()


@pytest.fixture
def fake_model(
    mcp_client: AsyncClient,
    session: AsyncSession,
    session_lock: asyncio.Lock,
    started_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> FakeModel:
    """Genie talks to this model, and reaches /mcp in the test's own process, with no server."""

    @asynccontextmanager
    async def open_locked_session() -> AsyncIterator[AsyncSession]:
        # Genie can save a text while a Tool already runs. In the app each has its own session, but
        # here all share one, which cannot do two things at once.
        async with session_lock:
            # When a caller leaves, a query can be cancelled, which closes its connection. In the
            # app that ends one short session, but here the whole test lives on this connection. So
            # the shield lets a session that was opened finish first.
            with anyio.CancelScope(shield=True):
                yield session

    places = ("app.mcp.server", "app.mcp.tools", "app.agent.genie", "app.core.auth")
    for place in (*places, "app.api.routes.chat"):
        monkeypatch.setattr(f"{place}.open_session", open_locked_session)

    model = FakeModel()

    def connect_to_model(**settings) -> AsyncOpenAI:
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(model.answer))
        return AsyncOpenAI(**settings, http_client=http, max_retries=0)  # a retry would wait

    def connect_to_mcp(params: dict, **settings) -> MCPServerStreamableHttp:
        def make_client(**options) -> httpx2.AsyncClient:
            return httpx2.AsyncClient(transport=httpx2.ASGITransport(started_app), **options)

        return MCPServerStreamableHttp(params | {"httpx_client_factory": make_client}, **settings)

    monkeypatch.setattr("app.agent.genie.AsyncOpenAI", connect_to_model)
    monkeypatch.setattr("app.agent.genie.MCPServerStreamableHttp", connect_to_mcp)
    # _env_file=None stops Settings from reading the real .env.
    settings = Settings(_env_file=None, llm_api_key="test-key")
    monkeypatch.setattr("app.agent.genie.get_settings", lambda: settings)
    return model
