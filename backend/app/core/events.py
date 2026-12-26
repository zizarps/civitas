"""Domain events: queued on the session, published only after a successful commit."""

import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import Permission
from app.core.redis import get_redis

logger = logging.getLogger("civitas")
CHANNEL_PREFIX = "civitas:org:"

INCIDENT_READERS = (Permission.INCIDENTS_READ, Permission.INCIDENTS_READ_ASSIGNED)


@dataclass(frozen=True)
class Event:
    type: str
    data: dict[str, Any] = field(default_factory=dict)
    # Delivered to users holding any of these permissions...
    permissions: tuple[Permission, ...] = ()
    # ...or only to these users, when given.
    user_ids: tuple[uuid.UUID, ...] = ()


def emit(db: AsyncSession, event: Event) -> None:
    db.sync_session.info.setdefault("events", []).append(event)


async def publish(org_id: uuid.UUID, event: Event) -> None:
    message = json.dumps(
        {
            "type": event.type,
            "data": event.data,
            "permissions": list(event.permissions),
            "user_ids": [str(user_id) for user_id in event.user_ids],
        },
        default=str,
    )
    try:
        await get_redis().publish(f"{CHANNEL_PREFIX}{org_id}", message)
    except RedisError:
        # The data is already committed. Clients converge on their next refetch.
        logger.exception("Could not publish event %s", event.type)


async def commit(db: AsyncSession) -> None:
    info = db.sync_session.info
    events: list[Event] = info.pop("events", [])
    await db.commit()
    org_id = info.get("org_id")
    if org_id is not None:
        for event in events:
            await publish(org_id, event)
