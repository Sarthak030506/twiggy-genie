"""Alembic runs this file for every command. It connects and compares against our models."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.settings import get_settings
from app.models import Base


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def connect_and_run_migrations(database_url: str) -> None:
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        # Alembic is synchronous. run_sync gives it an ordinary Connection over the async one.
        await connection.run_sync(run_migrations)
    await engine.dispose()


# A test passes in its own connection. A person on the command line does not.
test_connection = context.config.attributes.get("connection")

if test_connection is not None:
    run_migrations(test_connection)
else:
    fileConfig(context.config.config_file_name)
    database_url = get_settings().database_url
    if not database_url:
        raise SystemExit("DATABASE_URL is empty. Set it in apps/backend/.env.")
    asyncio.run(connect_and_run_migrations(database_url))
