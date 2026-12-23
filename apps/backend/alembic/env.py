"""Alembic runs this file for every command. It connects and compares against our models."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, create_engine

from app.core.settings import get_settings
from app.models import Base


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


# A test passes in its own connection. A person on the command line does not.
test_connection = context.config.attributes.get("connection")

if test_connection is not None:
    run_migrations(test_connection)
else:
    fileConfig(context.config.config_file_name)
    database_url = get_settings().database_url
    if not database_url:
        raise SystemExit("DATABASE_URL is empty. Set it in apps/backend/.env.")
    with create_engine(database_url).connect() as connection:
        run_migrations(connection)
