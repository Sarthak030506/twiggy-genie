"""A throwaway Postgres for the test run. It never reads DATABASE_URL, so it cannot touch Neon."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import pixeltable_pgserver
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.database import get_session
from app.core.rate_limit import eval_token_limit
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
async def client(session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """Calls the app directly, with no server. Every request uses the test's own session."""
    app.dependency_overrides[get_session] = lambda: session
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
