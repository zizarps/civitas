# ADR 0001: Modular monolith

Status: accepted

## Context
CIVITAS covers many domains (incidents, dispatch, shifts, mapping) that share transactions: assigning a unit changes an incident, a resource, a timeline and an audit trail atomically. The target operator is a municipality with a small IT team.

## Decision
One FastAPI application, divided in `app/modules/<domain>`. Each module owns its models, schemas, service and router. Modules call each other's *services*, never each other's routers. Cross-module side effects that do not need the same transaction travel as events (see ADR 0004).

## Alternatives
- **Microservices**: distributed transactions and operational cost without a scaling need that justifies them.
- **Unstructured monolith**: cheaper at first, impossible to split later.

## Consequences
A module can be extracted by replacing service calls with a client. Until then there is one deployment, one database and one migration history.
