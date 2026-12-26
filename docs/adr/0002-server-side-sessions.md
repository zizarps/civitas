# ADR 0002: Opaque server-side sessions instead of JWT

Status: accepted

## Context
The product requires listing and revoking sessions. An operator dismissed at noon must lose access at noon.

## Decision
A 256-bit random token travels in an `HttpOnly`, `SameSite=Strict` cookie. Only its SHA-256 digest is stored. Every request resolves the session, the user, the role and its permissions from the database.

State-changing requests and WebSocket handshakes also require an allowed `Origin`, as a second CSRF barrier.

## Alternatives
- **JWT access + refresh tokens**: revocation needs a denylist, which is a session table with extra steps. Tokens in `localStorage` are readable by any injected script.

## Consequences
One indexed query per request. If that ever matters, the lookup can be cached in Redis and invalidated on revocation.
