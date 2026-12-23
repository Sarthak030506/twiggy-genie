"""A throwaway Postgres for the test run. It never reads DATABASE_URL, so it cannot touch Neon."""

from collections.abc import AsyncIterator
from pathlib import Path

import pixeltable_pgserver
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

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


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    # Tests flush but never commit. Closing the session rolls everything back.
    async with AsyncSession(engine) as session:
        yield session
