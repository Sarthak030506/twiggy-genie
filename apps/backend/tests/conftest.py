"""A throwaway Postgres for the test run. It never reads DATABASE_URL, so it cannot touch Neon."""

from collections.abc import Iterator
from pathlib import Path

import pixeltable_pgserver
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"


@pytest.fixture(scope="session")
def engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    # "delete" stops the server and removes its files on cleanup.
    server = pixeltable_pgserver.get_server(
        tmp_path_factory.mktemp("postgres"), cleanup_mode="delete"
    )
    engine = create_engine(server.get_uri(driver="psycopg"))
    # The tables come from the migration, so the file that runs on Neon is the one under test.
    with engine.begin() as connection:
        config = Config(ALEMBIC_INI)
        config.attributes["connection"] = connection  # alembic/env.py uses this one
        command.upgrade(config, "head")
    yield engine
    engine.dispose()
    server.cleanup()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    # Tests flush but never commit. Closing the session rolls everything back.
    with Session(engine) as session:
        yield session
