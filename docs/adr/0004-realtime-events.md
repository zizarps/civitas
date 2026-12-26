# ADR 0004: Real-time events through Redis Pub/Sub

Status: accepted

## Context
Operators need to see changes made by others within a second, including when several API processes run.

## Decision
Services queue events on the database session. After a successful commit they are published to `civitas:org:<id>`; each API process relays them to its WebSocket clients, filtered by the permission each event declares.

Events carry identifiers, not records. The client refetches through REST, so authorization lives in one place. Position updates are the exception: they carry coordinates, because refetching once per movement would be wasteful, and require `resources.read`.

## Alternatives
- **Polling**: simple, but slow or expensive.
- **PostgreSQL LISTEN/NOTIFY**: one less service, but Redis is already required by Celery and rate limiting.
- **Transactional outbox**: guarantees delivery. Not needed while events are only UI hints; it becomes necessary with the first external integration.

## Consequences
An event can be lost if Redis fails after the commit. The client refetches everything on reconnection, so the screen converges.
