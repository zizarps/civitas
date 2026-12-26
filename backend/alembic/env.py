import asyncio

from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app.core.config import get_settings
from app.models import Base

EXTENSION_TABLES = {"spatial_ref_sys", "geography_columns", "geometry_columns"}


def include_name(name: str | None, type_: str, _: object) -> bool:
    # Spatial indexes are written by hand in the migrations, so models do not know them.
    spatial = type_ == "index" and (name or "").startswith("gix_")
    return not spatial and not (type_ == "table" and name in EXTENSION_TABLES)


def run(connection: Connection) -> None:
    context.configure(
        connection=connection, target_metadata=Base.metadata, include_name=include_name
    )
    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    engine = create_async_engine(get_settings().owner_database_url)
    async with engine.connect() as connection:
        await connection.run_sync(run)
        await connection.commit()
    await engine.dispose()


asyncio.run(main())
