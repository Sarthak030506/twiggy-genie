"""The one database engine the whole app shares, and a session on it for each request."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.settings import get_settings

CONNECT_TIMEOUT = 10  # seconds; enough for a Neon database that has gone to sleep
QUERY_TIMEOUT = 20  # seconds; one stuck query fails before Genie's MCP_TIMEOUT of 30


@lru_cache  # the first call creates the engine; every later call returns that same one
def get_engine() -> AsyncEngine:
    database_url = get_settings().database_url
    if not database_url:
        raise RuntimeError("DATABASE_URL is empty. Set it in apps/backend/.env.")
    # Neon closes idle connections. pre_ping tests one before use and replaces it if it is dead.
    # The two limits go to asyncpg, which by default lets a query wait for ever.
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"timeout": CONNECT_TIMEOUT, "command_timeout": QUERY_TIMEOUT},
    )


async def get_session() -> AsyncIterator[AsyncSession]:
    """One session per request, closed at the end. It never commits: the service does that."""
    # Without expire_on_commit=False, reading an object after a commit would query the database,
    # which an async session cannot do by itself.
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        yield session


# For code that must not hold a session all the time: "async with open_session() as session:"
open_session = asynccontextmanager(get_session)
