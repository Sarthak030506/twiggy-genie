"""The one database engine the whole app shares, and a session on it for each request."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.settings import get_settings


@lru_cache  # the first call creates the engine; every later call returns that same one
def get_engine() -> AsyncEngine:
    database_url = get_settings().database_url
    if not database_url:
        raise RuntimeError("DATABASE_URL is empty. Set it in apps/backend/.env.")
    # Neon closes idle connections. pre_ping tests one before use and replaces it if it is dead.
    return create_async_engine(database_url, pool_pre_ping=True)


async def get_session() -> AsyncIterator[AsyncSession]:
    """One session per request, closed at the end. It never commits: the service does that."""
    # Without expire_on_commit=False, reading an object after a commit would query the database,
    # which an async session cannot do by itself.
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        yield session


# For code that must not hold a session all the time: "async with open_session() as session:"
open_session = asynccontextmanager(get_session)
