from collections.abc import Iterator

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core import database
from app.core.settings import Settings
from app.models import Customer
from tests.conftest import undone_session


@pytest.fixture(autouse=True)
def forget_engine() -> Iterator[None]:
    """get_engine() remembers its engine, so clear it around each test."""
    database.get_engine.cache_clear()
    yield
    database.get_engine.cache_clear()


def use_database_url(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    # _env_file=None stops Settings from reading the real .env.
    settings = Settings(_env_file=None, database_url=url)
    monkeypatch.setattr(database, "get_settings", lambda: settings)


def test_empty_database_url_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    use_database_url(monkeypatch, "")

    with pytest.raises(RuntimeError, match="DATABASE_URL is empty"):
        database.get_engine()


def test_every_call_returns_the_same_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    # Creating an engine does not connect, so this made-up host is never contacted.
    use_database_url(monkeypatch, "postgresql+asyncpg://user:password@example.invalid/db")

    assert database.get_engine() is database.get_engine()


async def test_a_query_that_takes_too_long_is_stopped(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_database_url(monkeypatch, engine.url.render_as_string(hide_password=False))
    monkeypatch.setattr(database, "QUERY_TIMEOUT", 0.5)  # so the test does not wait 20 seconds
    limited = database.get_engine()

    async with limited.connect() as connection:
        with pytest.raises(TimeoutError):
            await connection.execute(text("SELECT pg_sleep(5)"))
    await limited.dispose()


async def test_a_commit_in_one_test_is_gone_in_the_next(engine: AsyncEngine) -> None:
    count = select(func.count()).select_from(Customer)

    async with undone_session(engine) as session:
        session.add(Customer())
        await session.commit()
        assert await session.scalar(count) == 1

    async with undone_session(engine) as session:
        assert await session.scalar(count) == 0
