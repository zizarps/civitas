# ADR 0003: Tenant isolation with row-level security

Status: accepted

## Context
Several municipalities share one database. A single forgotten `WHERE organization_id = ...` would leak one municipality's incidents to another.

## Decision
Two barriers:
1. Services filter and write `organization_id` explicitly.
2. PostgreSQL row-level security on every tenant table. The API connects as `civitas_app`, which does not own the tables, and each transaction sets `app.org_id`. Without that setting, tenant tables return no rows and reject writes.

Migrations and maintenance tasks use the owner role. `audit_logs` and `incident_events` are append-only for the API role: it holds no `UPDATE` or `DELETE` grant on them.

Identity tables (`users`, `roles`, `user_sessions`, `organizations`) are outside RLS because they are read before the tenant is known. They are filtered in the identity service and covered by authorization tests.

## Alternatives
- **Schema or database per tenant**: stronger isolation, but migrations and cross-tenant administration multiply with each municipality.

## Consequences
Tests run as `civitas_app` so that policies are exercised. Background jobs must state which organization they act for.
