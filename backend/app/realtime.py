"""Relays organization events from Redis to connected browsers."""

import asyncio
import contextlib
import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError

from app.core.context import SESSION_COOKIE, origin_allowed, resolve_session
from app.core.db import SessionFactory
from app.core.events import CHANNEL_PREFIX
from app.core.redis import get_redis

logger = logging.getLogger("civitas")
router = APIRouter()

SESSION_CHECK_SECONDS = 20
QUEUE_LIMIT = 200


@dataclass(eq=False)
class Client:
    organization_id: uuid.UUID
    user_id: uuid.UUID
    permissions: frozenset[str]
    queue: asyncio.Queue[dict[str, Any]] = field(
        default_factory=lambda: asyncio.Queue(maxsize=QUEUE_LIMIT)
    )

    def wants(self, message: dict[str, Any]) -> bool:
        if message["user_ids"]:
            return str(self.user_id) in message["user_ids"]
        return not self.permissions.isdisjoint(message["permissions"])

    def push(self, message: dict[str, Any]) -> None:
        if self.queue.full():
            # A stalled client gets one instruction to reload instead of an endless backlog.
            while not self.queue.empty():
                self.queue.get_nowait()
            message = {"type": "resync", "data": {}}
        self.queue.put_nowait(message)


class Hub:
    def __init__(self) -> None:
        self.clients: set[Client] = set()

    async def run(self) -> None:
        while True:
            try:
                async with get_redis().pubsub() as pubsub:
                    await pubsub.psubscribe(f"{CHANNEL_PREFIX}*")
                    self._broadcast_resync()
                    async for raw in pubsub.listen():
                        if raw["type"] == "pmessage":
                            self._relay(raw["channel"], raw["data"])
            except RedisError, OSError:
                logger.exception("Realtime channel lost, retrying")
            await asyncio.sleep(2)

    def _broadcast_resync(self) -> None:
        for client in self.clients:
            client.push({"type": "resync", "data": {}})

    def _relay(self, channel: str, data: str) -> None:
        organization_id = uuid.UUID(channel.removeprefix(CHANNEL_PREFIX))
        message = json.loads(data)
        public = {"type": message["type"], "data": message["data"]}
        for client in self.clients:
            if client.organization_id == organization_id and client.wants(message):
                client.push(public)


hub = Hub()


async def _authenticate(websocket: WebSocket) -> Client | None:
    if not origin_allowed(websocket.headers.get("origin")):
        return None
    async with SessionFactory() as db:
        session = await resolve_session(db, websocket.cookies.get(SESSION_COOKIE))
        if session is None or session.organization_id is None:
            return None
        return Client(
            session.organization_id, session.user_id, frozenset(session.user.role.permissions)
        )


async def _send(websocket: WebSocket, client: Client) -> None:
    while True:
        await websocket.send_json(await client.queue.get())


async def _watch_session(websocket: WebSocket, client: Client) -> None:
    """Close the socket when the session ends or its access changes."""
    while True:
        await asyncio.sleep(SESSION_CHECK_SECONDS)
        current = await _authenticate(websocket)
        if (
            current is None
            or current.permissions != client.permissions
            or current.organization_id != client.organization_id
        ):
            return
        await websocket.send_json({"type": "ping", "data": {}})


async def _receive(websocket: WebSocket) -> None:
    # The channel is one-way. Reading is only how a disconnection is noticed.
    while True:
        await websocket.receive_text()


@router.websocket("/ws")
async def realtime(websocket: WebSocket) -> None:
    client = await _authenticate(websocket)
    if client is None:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    hub.clients.add(client)
    tasks = [
        asyncio.create_task(_send(websocket, client)),
        asyncio.create_task(_watch_session(websocket, client)),
        asyncio.create_task(_receive(websocket)),
    ]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            error = task.exception()
            if error is not None and not isinstance(error, (WebSocketDisconnect, RuntimeError)):
                logger.error("Realtime client failed", exc_info=error)
    finally:
        hub.clients.discard(client)
        for task in tasks:
            task.cancel()
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):  # Already closed.
            await websocket.close(code=1008)
