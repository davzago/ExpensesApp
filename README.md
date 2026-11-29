# Expenses App

## Docker Setup

Requires Docker Engine and the Docker Compose plugin. Create a root `.env`
from `.env.example` if one does not already exist and set `POSTGRES_PASSWORD`
to a private value. Compose uses the same credentials for the database and API;
no separate `DATABASE_URL` is needed for this stack.

### Start the Application

Run from the project root (the directory containing `compose.yaml`) to build
and start the frontend, backend, and database in the background, waiting until
the services are ready:

```sh
docker compose up --build -d --wait
```

Check the running services:

```sh
docker compose ps
```

Open http://localhost:8080 (or the `FRONTEND_PORT` configured in `.env`).
This is a deployment-style build, not a hot-reloading development server.

## Service Communication

```text
Browser -> localhost:8080 -> frontend (nginx)
                               /api/* -> backend:8000 -> db:5432
```

Only nginx is published, on localhost. Compose provides private service-name
DNS for `backend` and `db`. The browser must use relative `/api/...` URLs, not
Docker service names. nginx strips `/api/` before forwarding requests, so
`/api/expenses` reaches `/expenses`. Same-origin requests need no CORS
configuration. Neither PostgreSQL nor the backend is exposed to the host.

The expense screen reads and writes PostgreSQL through the API. Add an expense,
select its title to expand the details, or use Remove (with confirmation).
The total panel supports calendar years, calendar months, and Monday–Sunday
weeks. Choose any date within the period you want to view. The table always
shows all expenses, independently of the selected total period.

Amounts are positive, stored as exact decimal values, and displayed in EUR.
Expenses store only a calendar date (`YYYY-MM-DD`), without a time or timezone.
Existing timestamp values are converted to their calendar date automatically
on backend startup. This is a local,
single-user workspace: expense endpoints do not require authentication.

PostgreSQL must be healthy before the API starts. The API creates missing tables
on startup and its healthcheck queries PostgreSQL. A targeted, repeatable migration
converts the existing expense timestamp column to a date. Other schema changes
still need a migration strategy.

## Verification

```sh
curl --fail http://localhost:8080/
curl --fail http://localhost:8080/api/health
curl --fail http://localhost:8080/api/openapi.json
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'
```

`/api/health` returns `{"status":"ok"}` only if the backend can query the database.

Run the repeatable integration check against the running stack (Python 3,
no extra packages needed):

```sh
python scripts/smoke_test.py http://localhost:8080
```

It checks the served frontend, database connectivity, create/list/delete,
validation, and all three totals through nginx. It removes only the expenses
it creates. See `Backend/README.md` for the isolated backend unit tests.

If port 8080 is already occupied, set `FRONTEND_PORT=8081` in `.env`, then use
http://localhost:8081 and pass that URL to the smoke test instead.

## Module Boundaries

- `FrontEnd/` builds the React UI and serves it with nginx. It only depends on
  the `/api` HTTP contract, not on database details.
- `Backend/` exposes JSON endpoints and owns schema creation and database access.
- `db` runs PostgreSQL independently with its own persistent volume. `Database/`
  contains legacy database artifacts, not a fourth runtime service.

You can replace the frontend or backend implementation while preserving its
HTTP contract, service name, and internal port. Replacing PostgreSQL with another
database engine also requires a compatible backend driver/schema implementation
and data migration; it is not simply an image swap. nginx re-resolves the backend
service name so backend container replacement does not require a frontend rebuild.

The current API contract is documented at http://localhost:8080/api/docs and in
`Backend/README.md`. The new UI uses the `expenses` table; older `t_expence`
records are retained but are not automatically migrated into it.

## Operations

```sh
docker compose logs -f
docker compose up --build -d --wait
docker compose down
```

Database data is stored in the `postgres_data` named volume and survives normal
shutdowns and container replacement. `docker compose down --volumes` permanently
deletes that data; do not use it unless you intend to reset the database.

PostgreSQL credentials initialize a new volume only. Changing `.env` does not
change credentials in an existing database. Do not attach older PostgreSQL data
directories to this PostgreSQL 17 volume without a supported migration.

The older `docker-compose.test.yml` and `Database/docker-compose.yml` are legacy
configurations. Use the root `compose.yaml` with the commands above.

For public deployment, add HTTPS, backups, and review application authentication
and API validation first. The current stack is bound to localhost intentionally.
