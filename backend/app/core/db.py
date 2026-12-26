import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, DateTime, MetaData, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, SessionTransaction, mapped_column

from app.core.config import get_settings


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
    }


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)


def utcnow() -> datetime:
    return datetime.now(UTC)


engine = create_async_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)

_SET_ORG = text("SELECT set_config('app.org_id', :org_id, true)")


@event.listens_for(Session, "after_begin")
def _apply_tenant(session: Session, _: SessionTransaction, connection: Connection) -> None:
    """Row-level security reads app.org_id, which lasts one transaction."""
    org_id = session.info.get("org_id")
    if org_id is not None:
        connection.execute(_SET_ORG, {"org_id": str(org_id)})


async def bind_organization(db: AsyncSession, org_id: uuid.UUID | None) -> None:
    """Scope this session, including a transaction already in progress, to one tenant."""
    db.sync_session.info["org_id"] = org_id
    if db.in_transaction():
        await db.execute(_SET_ORG, {"org_id": str(org_id or "")})


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:
        yield session
