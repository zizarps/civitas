# Architecture

CIVITAS is a modular monolith: one API process, one database, one web application. The reasons are in [the decision records](adr).

## Backend

`backend/app/core` holds what every module shares: settings, sessions, tenancy, permissions, events, errors. Each folder in `backend/app/modules` owns its tables and rules.

| Module | Owns |
| --- | --- |
| `identity` | Organizations, users, roles, sessions |
| `organizations` | Creating, configuring, deactivating and entering a municipality |
| `incidents` | Incidents, categories, history, attachments |
| `dispatch` | Assignments and their progress |
| `resources` | Units and their logbook |
| `shifts` | Staff and shifts |
| `geo` | Sectors, places, density, search |
| `community` | Requests and their history, commitments, meetings, organizations, departments |
| `operations` | Overview, alerts, activity |
| `analytics` | Summaries over incidents, and their report |
| `notifications` | Inbox, preferences and emails |
| `audit` | Append-only log |

`backend/app/demo` contains the fictional organizations, the street networks they use and the simulator. It calls the same services as the API, so it cannot bypass a rule.

### A request

1. The session cookie identifies the user, and the `Origin` header is checked on writes.
2. The transaction sets `app.org_id`. Row-level security hides every other tenant from then on.
3. The service checks the permission, locks what it will change and writes the change, the history and the audit entry in one transaction.
4. After the commit, the events go to Redis. Each API process forwards them to the sockets whose user may see them.

### Superadministrators

A superadministrator belongs to no municipality, and their session points at the one they are working in. Changing it is recorded in that municipality's audit log. On a new installation there is none, so only the routes that list, create and enter municipalities work without one.

Creating a municipality adds its first administrator and, if wanted, the usual categories in the same transaction. Deactivating it closes the sessions of its accounts and keeps its records. Nothing in the interface deletes one.

### Reports

`app/core/pdf.py` holds the letterhead, type and tables of every PDF, written with ReportLab in a worker thread. Each module only describes its content in a `report.py`. Text from people is always escaped, because ReportLab reads markup that can load files. The API needs no browser or office suite to print.

### Emails

The notifications table is also the queue of emails: a notification and its pending email are saved together with the change they report. The worker sends what is due, so a mail server that is slow or down never holds a request ([ADR 0007](adr/0007-notification-emails.md)).

### Concurrency

- Editing an incident requires the version that was read. A stale edit gets a conflict, not a silent overwrite.
- Dispatch locks the incident and then the unit, always in that order.
- A partial unique index allows one active assignment per unit, and an exclusion constraint refuses overlapping shifts. Both hold even if the code is wrong.

### Known limit

An event is lost if the process dies between the commit and the publish. Screens recover when they reconnect or refetch. A transactional outbox is on the roadmap.

## Frontend

`src/api` has the typed client generated from OpenAPI, the session and the socket. Server data lives in TanStack Query; Zustand only keeps preferences and toasts. An event marks queries as stale, and several events close together cause one refetch. Unit positions are the exception: they patch the cache directly.

`src/map/MapView.tsx` wraps MapLibre. Priority marks, unit codes and labels are drawn on a canvas when needed, so the data layers need no font server and still work if the base map is down.

Demo incidents and units follow the streets in `backend/app/demo/streets`, extracted from OpenStreetMap ([ADR 0005](adr/0005-base-map.md)).

Boundaries drawn in the administration are trimmed to their neighbours, and sectors are archived rather than deleted ([ADR 0006](adr/0006-territory-editing.md)).

Priority always has a shape as well as a colour: triangle, diamond, square, circle.

## Data model

```mermaid
erDiagram
  organizations ||--o{ users : has
  organizations ||--o{ incidents : has
  organizations ||--o{ audit_logs : has
  roles ||--o{ users : grants
  users ||--o{ user_sessions : opens
  users ||--o{ notifications : receives
  users |o--o| staff_members : "may be"
  incident_categories |o--o{ incident_categories : contains
  incident_categories ||--o{ incidents : classifies
  sectors |o--o{ incidents : locates
  incidents ||--o{ incident_events : records
  incidents ||--o{ incident_attachments : keeps
  incidents ||--o{ assignments : needs
  resources ||--o{ assignments : attends
  resources ||--o{ resource_logs : records
  sectors |o--o{ resources : covers
  staff_members ||--o{ shifts : works
  resources |o--o{ shifts : crewed
  sectors |o--o{ community_requests : locates
  community_organizations |o--o{ community_requests : submits
  departments |o--o{ community_requests : handles
  community_requests ||--o{ community_request_events : records
  community_requests |o--o{ community_commitments : leads_to
  community_meetings |o--o{ community_commitments : leads_to
  departments ||--o{ community_commitments : answers_for
```

Every table except `roles`, `organizations`, `users` and `user_sessions` belongs to a tenant through `organization_id` and has a row-level security policy.
