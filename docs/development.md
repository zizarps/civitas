# Development

You need Python 3.14 or newer, Node 24 or newer, and PostgreSQL 17 with PostGIS. CI and the Docker images use Python 3.15 and Node 26. Redis is optional: a small in-memory substitute is included.

## Database

Create the two roles and the databases as a superuser:

```sql
CREATE ROLE civitas_owner LOGIN BYPASSRLS PASSWORD 'civitas_owner';
CREATE ROLE civitas_app LOGIN PASSWORD 'civitas_app';
CREATE DATABASE civitas OWNER civitas_owner;
CREATE DATABASE civitas_test OWNER civitas_owner;
```

In each database, run `CREATE EXTENSION postgis;` and `CREATE EXTENSION btree_gist;`.

## Backend

```sh
cd backend
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
export DEMO_MODE=true         # PowerShell: $env:DEMO_MODE = "true"
alembic upgrade head
python -m app.cli bootstrap
```

Then, each in its own terminal with the same variables:

```sh
python -m devtools.redis_server      # only without a real Redis
uvicorn app.main:app --port 8000 --reload
python -m app.demo.simulator
```

To see the emails, turn the demo off and run `python -m devtools.smtp_server`, which prints them instead of delivering them. Set `SMTP_HOST=127.0.0.1`, `SMTP_PORT=1025`, `SMTP_SECURITY=none` and `MAIL_FROM=avisos@municipio.example` for the API and for the worker, which needs a real Redis: `celery -A app.worker worker --beat`.

## Frontend

```sh
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. Vite forwards `/api` to port 8000.

After changing an endpoint, refresh the contract:

```sh
cd backend && python -m app.cli export-openapi ../docs/openapi.json
cd ../frontend && npm run gen:api
```

The fonts of the PDF reports come from the web font. After updating it, run `python -m devtools.build_fonts` in `backend`, with `fonttools` and `brotli` installed.

## Tests

`pytest` uses `civitas_test` and never touches `civitas`. Set `TEST_REDIS_URL` to test against a real Redis.

`npm run test:e2e` needs the demo running. Set `E2E_BASE_URL` for another address, and `E2E_CHANNEL=msedge` or `chrome` to use an installed browser instead of downloading one.
