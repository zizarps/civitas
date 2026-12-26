"""Owner-role database access for migrations, seeding and scheduled maintenance.

Never import this module from a request path: the owner bypasses row-level security.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


@asynccontextmanager
async def owner_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(get_settings().owner_database_url, poolclass=NullPool)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session
    finally:
        await engine.dispose()
