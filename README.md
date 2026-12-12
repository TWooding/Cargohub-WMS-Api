# CargoHUB WMS API v2

FastAPI + PostgreSQL, achter nginx, volledig in Docker. De oude API (v1) staat in [`legacy/`](legacy/) en op de `legacy` branch.

## Starten

Vereist: [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
cp .env.example .env      # optioneel, defaults werken ook
docker compose up -d --build
```

| Wat                | URL                                     |
| ------------------ | --------------------------------------- |
| Swagger UI         | http://localhost:8080/docs              |
| ReDoc              | http://localhost:8080/redoc             |
| API (Postman)      | http://localhost:8080/api/v2/...        |
| Health check       | http://localhost:8080/health            |
| PostgreSQL         | `localhost:5432` (user/pass/db: `cargohub`) |

Beveiligde endpoints vereisen authenticatie volgens het Auth System Design: een sessiecookie (`POST /api/v2/auth/login`), een bearer token (`login` met `"mode": "token"`) of een API key in de header `X-API-Key` (de v1-naam `API_KEY` werkt ook). Welke methods een rol mag staat in de permissiematrix in [`auth_seed.py`](app/backend/services/auth_seed.py); een resource die er niet in staat geeft 403.

Bij de eerste start wordt een beheerder aangemaakt uit `BOOTSTRAP_ADMIN_USERNAME` / `BOOTSTRAP_ADMIN_PASSWORD` (dev-defaults: `admin` / `change-me-please-123`, minimaal 12 tekens). Zet in productie een eigen `JWT_SECRET` (min. 32 tekens) en `COOKIE_SECURE=true`. Met `LOG_LEVEL` (default `INFO`) stel je het logniveau in. Extra gebruiker: `docker compose exec api python -m app.cli create-user --username ... --email ...`.

Is de database leeg (alle domeintabellen zonder rijen), dan laadt de API bij het opstarten de v1-data uit [`legacy/data`](legacy/data/) via [`db_seed.py`](app/backend/db_seed.py): ~80.000 rijen, in één transactie, waarna de id-sequences achter de hoogste id worden gezet. Staat er al data in, dan wordt niets gedaan. Uitzetten met `SEED_LEGACY_DATA=false`. Opnieuw seeden: `docker compose down -v` en weer starten. `user.json` wordt niet geseed (plaintext v1-keys) en zit ook niet in de image.

De `app/` map is in de container gemount met hot reload: wijzigingen zijn direct actief. Na een wijziging in `pyproject.toml` opnieuw bouwen met `docker compose up -d --build api`.

Handige commando's:

```bash
docker compose logs -f api          # logs van de API
docker compose exec api pytest      # tests draaien
docker compose down                 # stoppen
docker compose down -v              # stoppen + database wissen
```

## Containers

```
Postman / browser ──► nginx (:8080) ──► api: FastAPI/uvicorn (:8000) ──► db: PostgreSQL (:5432)
```

## Docker image

De Dockerfile is multi-stage: `builder` → `runtime` → `dev`.

| Stage | Inhoud | Wie bouwt hem |
| ----- | ----- | -------------- |
| `builder` | lost dependencies uit `uv.lock` op in `/opt/venv` | tussenstap |
| `runtime` | venv + `app/` + `legacy/data` (seed-data), draait als non-root user `app` (uid 1000) | CI → GHCR (`--target runtime`) |
| `dev` | runtime + dev-group (pytest, httpx) + `tests/` | `docker compose` (`target: dev`) |

- `docker compose up -d --build` bouwt het `dev`-image, zodat `docker compose exec api pytest` blijft werken.
- CI (`.github/workflows/docker-deploy.yml`) publiceert het compacte `runtime`-image op GHCR: zonder dev-dependencies en zonder testcode.
- Productie lokaal bouwen: `docker build --target runtime .` — een kale `docker build .` levert het dev-image op (`dev` is de laatste stage).

## Mappenstructuur

```
app/
├── main.py                 # FastAPI app: middleware + routers koppelen
├── core/
│   └── config.py           # instellingen uit environment variables
├── frontend/               # HTTP-laag: alleen endpoints (controllers)
│   ├── router.py           # verzamelt alle routers, publiek vs. beveiligd
│   └── endpoints/          # één bestand per resource (warehouses.py, ...)
├── middleware/             # alles tussen request en endpoint
│   ├── auth.py             # principal (cookie/bearer/API key) + permissiecheck
│   ├── rate_limit.py       # brute-force bescherming
│   ├── request_context.py  # request-id + security headers
│   └── request_timing.py   # request logging + X-Process-Time header
└── backend/                # data-laag
    ├── database.py         # engine + session per request
    ├── models/             # SQLModel tabellen + request/response schema's
    └── services/           # business logic / database queries
tests/                      # pytest, draait op in-memory SQLite
Dockerfile                  # multi-stage: runtime (CI/GHCR) + dev (compose)
docker/nginx/default.conf   # reverse proxy config
legacy/                     # API v1 (alleen ter referentie)
```

**Een nieuwe resource toevoegen** (bijv. `clients`), met `warehouses` als voorbeeld:

1. Model in `app/backend/models/client.py` en exporteren in `models/__init__.py`
2. Queries in `app/backend/services/client_service.py`
3. Endpoints in `app/frontend/endpoints/clients.py`
4. Router registreren in `app/frontend/router.py`
5. Tests in `tests/test_clients.py`

Tabellen worden bij het opstarten automatisch aangemaakt (`create_all`). Bij schemawijzigingen aan bestaande tabellen: `docker compose down -v` of later overstappen op Alembic migraties.

## Contribution Guidelines

### Commit Messages

We follow the [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) specification for our commit messages. This means that each commit message should start with a type (e.g., feat, fix, chore) followed by a short description of the change.

### Package Manager

We use [uv](https://docs.astral.sh/uv/getting-started/installation/). Docker installeert alles zelf; lokaal (voor je IDE) kan dat met:

```bash
uv sync
```
