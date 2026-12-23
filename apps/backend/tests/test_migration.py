from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine

from app.models import Base


def test_migration_matches_the_models(engine: Engine) -> None:
    # This does not compare CHECK constraints. The model tests cover those, by breaking each one.
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert differences == []
