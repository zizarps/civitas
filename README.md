# CIVITAS

[![CI](https://github.com/zizarps/civitas/actions/workflows/ci.yml/badge.svg)](https://github.com/zizarps/civitas/actions/workflows/ci.yml)

Open-source municipal public safety and community operations management platform, built with FastAPI, React and PostGIS.

[Versión en español](README.es.md)

![Operations center: queue, map with historical density, and live activity](docs/images/operations-density.png)

Municipal safety teams in Chile take calls, send patrols and plan shifts. CIVITAS puts that work in one place: an operator registers an incident, picks a unit and follows it on a live map, and every step stays in the record. The interface is in Spanish. The code and documentation are in English.

## What it does

- **Operations center.** Queue by priority, live map, alerts for incidents that wait too long, activity feed.
- **Incidents.** Registration on a map, filters, search, notes, attachments, full history, CSV export and a PDF sheet for each one.
- **Dispatch.** Available units sorted by distance. A person always decides who goes.
- **Map.** Sectors, units, places, historical density, distance measuring, search over the platform's own data.
- **Resources.** Vehicles, motorcycles and foot patrols, with status, mileage and a logbook.
- **Shifts.** Weekly calendar with coverage per turn. Overlaps are refused by the database itself.
- **Community.** Neighbours' requests with referral to municipal departments, commitments with due dates, meetings, satisfaction, and infrastructure problems that keep coming back.
- **Analytics.** Comparison between periods, median response times, load by weekday and hour. Any period downloads as a PDF report.
- **Administration.** Municipalities, accounts, eight roles, categories, sectors and places drawn on the map, open sessions, audit log.
- **Notifications.** Live, with an inbox, and by email for those who ask. Each person chooses what they receive.

It does not profile people, recognize faces or predict crime by individuals, and contributions that add those will not be accepted.

## Run the demo

You need Docker with Compose.

```sh
git clone https://github.com/zizarps/civitas.git
cd civitas
docker compose up --build
```

Open <http://localhost:8080> and pick a role on the sign-in page. The map shows real streets of Santiago and Providencia. The people, units and incidents are invented, and none of it comes from those municipalities. A simulator plays the crews. The map needs an internet connection.

Before using it for anything real, read [Deployment](docs/deployment.md).

## How it is built

```mermaid
flowchart LR
  browser[React app] -->|HTTPS and WebSocket| nginx[Nginx]
  nginx --> api[FastAPI]
  api -->|restricted role, row-level security| db[(PostgreSQL and PostGIS)]
  api <-->|events| redis[(Redis)]
  worker[Celery worker] --> redis
  worker -->|retention, demo reset| db
  worker -.->|optional email| mail[Mail server]
  simulator[Demo simulator] --> db
  simulator --> redis
  browser -.->|map tiles| tiles[OpenFreeMap]
```

A few decisions that shape the code:

- Tenants are separated twice: by explicit filters and by PostgreSQL row-level security ([ADR 0003](docs/adr)).
- Permissions are checked on the server. The interface only hides what would fail.
- Sessions live on the server and can be revoked. The browser holds an HttpOnly cookie.
- Events go out after the commit and carry identifiers, so a screen never shows a change that was rolled back.
- The audit log and incident history are append-only for the API's database role.

[ARCHITECTURE.md](docs/ARCHITECTURE.md) has the module map and the data model. The API is documented at `/api/docs` while it runs, and in [openapi.json](docs/openapi.json).

## Screens

| Incidents | Dispatch on the map |
| --- | --- |
| ![Incident list and detail, light theme](docs/images/incidents.png) | ![Incident selected on the map](docs/images/operations.png) |
| **Shifts** | **Analytics** |
| ![Weekly shift calendar](docs/images/shifts.png) | ![Analytics page](docs/images/analytics.png) |
| **Community** | |
| ![Community requests, light theme](docs/images/community.png) | |

## Develop

See [Development](docs/development.md) to run it without containers. The checks are:

| Where | Command |
| --- | --- |
| `backend` | `ruff check .`, `mypy --strict app`, `pytest` |
| `frontend` | `npm run lint`, `npm run typecheck`, `npm test` |
| `frontend`, with the demo running | `npm run test:e2e` |

The end-to-end suite covers dispatch seen live from two sessions, role limits, shift conflicts, a community request from start to finish, and an accessibility scan of every module in both themes.

## Status

Version 0.8.0. What comes next is in the [roadmap](ROADMAP.md).

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)

Map data © OpenStreetMap contributors, tiles by OpenFreeMap. The street networks in `backend/app/demo/streets` and the drawing in `frontend/public/streets.svg` derive from OpenStreetMap and are available under the [ODbL](https://opendatacommons.org/licenses/odbl/1-0/), not the MIT license.
