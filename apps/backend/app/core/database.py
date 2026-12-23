"""The one database engine the whole app shares."""

from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.settings import get_settings


@lru_cache  # the first call creates the engine; every later call returns that same one
def get_engine() -> AsyncEngine:
    database_url = get_settings().database_url
    if not database_url:
        raise RuntimeError("DATABASE_URL is empty. Set it in apps/backend/.env.")
    # Neon closes idle connections. pre_ping tests one before use and replaces it if it is dead.
    return create_async_engine(database_url, pool_pre_ping=True)
