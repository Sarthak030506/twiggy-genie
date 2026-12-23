from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from app.models import Base


def find_differences(connection: Connection) -> list:
    return compare_metadata(MigrationContext.configure(connection), Base.metadata)


async def test_migration_matches_the_models(engine: AsyncEngine) -> None:
    # This does not compare CHECK constraints. The model tests cover those, by breaking each one.
    async with engine.connect() as connection:
        differences = await connection.run_sync(find_differences)

    assert differences == []
