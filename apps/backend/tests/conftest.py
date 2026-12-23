"""A throwaway Postgres for the test run. It never reads DATABASE_URL, so it cannot touch Neon."""

from collections.abc import Iterator

import pixeltable_pgserver
import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.models import Base


@pytest.fixture(scope="session")
def engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    # "delete" stops the server and removes its files on cleanup.
    server = pixeltable_pgserver.get_server(
        tmp_path_factory.mktemp("postgres"), cleanup_mode="delete"
    )
    engine = create_engine(server.get_uri(driver="psycopg"))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()
    server.cleanup()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    # Tests flush but never commit. Closing the session rolls everything back.
    with Session(engine) as session:
        yield session
