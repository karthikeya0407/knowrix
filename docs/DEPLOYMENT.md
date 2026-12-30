# Deployment Guide

How to run the Knowrix backend in production, keep it backed up, update it and roll it back
(Backend Phase 20, TD-092). Everything here was run and checked on 2026-12-23; the results are
in [phase-reports/BACKEND_PHASE_20_REPORT.md](phase-reports/BACKEND_PHASE_20_REPORT.md).

## What runs

```
               internet
                  │ HTTPS (443)
        ┌─────────▼─────────┐
        │  reverse proxy    │  Caddy or nginx on the server: TLS certificates, HTTP → HTTPS
        └─────────┬─────────┘
                  │ http://127.0.0.1:8080 (never published to other computers)
 ┌────────────────┼──────────────── docker-compose.prod.yml (project knowrix-prod) ───┐
 │        ┌───────▼───────┐  the web app's files, and /api forwarded to the API        │
 │        │  web (nginx)  │                                                           │
 │        └───────┬───────┘                                                           │
 │        ┌───────▼───────┐                         ┌───────────────┐                 │
 │        │ api (Uvicorn) │──── jobs (Redis) ──────►│ worker(Celery)│                 │
 │        └───┬───────┬───┘                         └───┬───────┬───┘                 │
 │            │       └──────── uploads volume ─────────┘       │                     │
 │   network "data" (internal: no internet)                     │ network "outside":  │
 │        ┌───▼──────────┐  ┌───────┐                           │ the Anthropic API   │
 │        │ postgres     │  │ redis │   migrate: runs once before api and worker      │
 │        └──────────────┘  └───────┘                                                 │
 └────────────────────────────────────────────────────────────────────────────────────┘
```

| Service | Image | Role |
|---|---|---|
| `postgres` | `pgvector/pgvector:pg18` | All data: users, documents, chunks, vectors, jobs, conversations, evaluations |
| `redis` | `redis:7-alpine` | Job queue, cache, rate-limit counters (nothing that cannot be rebuilt) |
| `migrate` | `knowrix-backend` | `alembic upgrade head`, then the app's database role; exits |
| `web` | `knowrix-web` | The web app (nginx): its files, and `/api` forwarded to the API; the one port on the server (8080) |
| `api` | `knowrix-backend` | The HTTP API, reached only through `web` |
| `worker` | `knowrix-backend` | Document processing and evaluation runs |
| `jaeger`, `prometheus`, `grafana` | official images | Optional monitoring (`--profile observability`) |

`frontend/Dockerfile` builds the web app and serves it with nginx as an unprivileged user;
the app and the API share one address, so the browser needs no CORS and the session cookie
stays strict. One image (`backend/Dockerfile`) serves `migrate`, `api` and `worker`. It contains the exact
packages of `uv.lock` and the embedding and reranking models, whose files are checked against
pinned SHA-256 checksums while the image is built (`app/prefetch.py`). Nothing is downloaded
when a container starts.

## Environments

| | Development | Test | Production |
|---|---|---|---|
| Started by | `docker compose up -d` + `uv run uvicorn` | `pytest` / CI | `docker-compose.prod.yml` |
| Settings | `backend/.env` | test settings in `tests/integration/conftest.py` | `.env.production` |
| `KNOWRIX_ENVIRONMENT` | `development` | `test` | `production` |
| Models | real (downloaded on first use) | stand-ins (no download) | real (inside the image) |
| Jobs | Celery worker or inline | inline | Celery worker |
| Interactive docs | `/docs` | `/docs` | hidden (404) |
| Database user | owner | owner | `knowrix_app` (rows only) |

With `KNOWRIX_ENVIRONMENT=production` the settings refuse to start if anything meant for
development or tests is set (`app/core/config.py`, `production_problems`): debug, query
logging, a missing secret or password, inline jobs, a cache or limits other than Redis, a
stand-in model, `*` in CORS, console logs, or a public `/metrics`. Every problem is listed at
once; no secret value is printed.

## First deployment

On a Linux server with Docker Engine 25 or newer and the Compose plugin (or on this laptop with
Docker Desktop), from the repository root:

1. **Settings with new secrets:**
   ```
   python3 deploy/make_env.py
   ```
   It writes `.env.production` (never committed; `.gitignore` covers it) with new random values
   for the database owner, the app's database role, Redis, the token-signing key and Grafana.
   It never prints them. Then edit two lines in `.env.production`:
   - `PROD_CORS_ORIGINS`: the frontend's address, for example `["https://knowrix.example.com"]`.
   - `PROD_ANTHROPIC_API_KEY`: your key, saved without showing it by
     `pwsh -NoProfile -File backend\scripts\set_anthropic_key.ps1 -Production` (or typed into
     the file yourself). Without it everything
     works except answers, which return 503 `service_unavailable`.
2. **Build and start** (about 2 minutes the first time):
   ```
   GIT_COMMIT=$(git rev-parse HEAD) docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build --wait
   ```
   `--wait` returns when every service is healthy, or fails if one is not.
3. **Check it:**
   ```
   python3 deploy/smoke_test.py http://127.0.0.1:8080
   ```
   13 checks: health, readiness, security headers, hidden docs, registration, login, an upload
   processed by the worker, four searches, an answer (or a clean 503 without a key), deletion,
   logout and refused token reuse.
4. **An administrator** (for evaluation runs and the job and system endpoints):
   ```
   docker compose -f docker-compose.prod.yml --env-file .env.production exec api python -m app.admin grant you@example.com
   ```
   To stop an account at once (it is signed out everywhere; `enable` lets it back in):
   ```
   docker compose -f docker-compose.prod.yml --env-file .env.production exec api python -m app.admin disable someone@example.com
   ```
   Limits for the whole server, so one shared invite code cannot multiply the per-account ones
   (in `.env.production`, 0 = no limit): `PROD_REGISTRATION_MAX_USERS` (default 50),
   `PROD_CHAT_TOTAL_DAILY_SPEND_LIMIT_USD` (default 2) and `PROD_STORAGE_TOTAL_QUOTA_BYTES`
   (default 5 GiB). Keep a spending limit in the Anthropic Console as well.
5. **HTTPS** with a reverse proxy (next section), then the frontend can use the API.

## HTTPS and the reverse proxy

The web app (and through it the API) is published on `127.0.0.1:8080` only: other computers
cannot reach it directly.
Put a TLS proxy on the server in front of it. With [Caddy](https://caddyserver.com) (automatic
certificates), the whole `/etc/caddy/Caddyfile` is:

```
api.knowrix.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

With nginx, inside the `server { listen 443 ssl; ... }` block:

```
location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto https;
    proxy_buffering off;            # answers stream (server-sent events)
    client_max_body_size 26m;       # uploads up to KNOWRIX_MAX_UPLOAD_BYTES
}
```

**Client addresses.** Through Docker's published port every request reaches the web server from
the network's gateway. The web server takes the client's address from `X-Forwarded-For` when the
request comes from a private network (the proxy on the server, by way of that gateway) and
passes it on; the API trusts `X-Forwarded-For` only from the web server's fixed address
(`172.29.57.10`, `FORWARDED_ALLOW_IPS`). So login rate limits count each real client separately,
and a forged header from anywhere else is ignored. This is safe only while the port is bound to
`127.0.0.1`: **never change it to `0.0.0.0`**. If `172.29.57.0/24` is already used on the server,
set `PROD_OUTSIDE_SUBNET`, `PROD_OUTSIDE_GATEWAY` and `PROD_WEB_ADDRESS` (an address in
that range) in `.env.production`.

In production every response carries `Strict-Transport-Security` (one year), so browsers that
reached the API over HTTPS will not use plain HTTP again.

## Configuration and secrets

| Where | What |
|---|---|
| `.env.production` | Secrets and the settings `docker-compose.prod.yml` passes on, each with a `PROD_` name (below). Readable by its owner only (`chmod 600`, done by `make_env.py` on Linux). |
| `.env.production.backend` (optional) | Any other `KNOWRIX_*` setting from `backend/.env.example`, for the API, worker and migrations only |
| `backend/Dockerfile` | Production defaults: `KNOWRIX_ENVIRONMENT=production`, upload folder, model folder, `/metrics` off |

**Why `PROD_` names.** Docker Compose prefers a terminal's own variables over `--env-file`, and
some terminals load the development `.env` by themselves (VS Code with
`python.terminal.useEnvFile`). With the development names, its `POSTGRES_PASSWORD` would
replace the production one and the migration would fail with "password authentication failed".
No development file uses a `PROD_` name; the Compose file hands each value to the containers
under the name they expect (`PROD_JWT_SECRET_KEY` becomes `KNOWRIX_JWT_SECRET_KEY`). A file made
before this change is converted by running `python3 deploy/make_env.py` again (values kept).

Each container gets only what it needs: the API and worker receive the app role's database
password, not the owner's; the Grafana password reaches only Grafana. A newer release that adds
a secret: run `python3 deploy/make_env.py` again; it appends only the missing secrets and keeps
every existing value.

**Rotating a secret:** change it in `.env.production`, then `up -d` again (Compose recreates
the containers that use it).
- `PROD_JWT_SECRET_KEY`: every signed-in user must sign in again.
- `PROD_APP_DATABASE_PASSWORD`: `migrate` sets the new password on its next run.
- `PROD_POSTGRES_PASSWORD`: the database keeps its first password. Change it inside the database
  first (`ALTER ROLE knowrix PASSWORD '...'` through `docker compose exec postgres psql`), then
  in the file.
- `PROD_REDIS_PASSWORD`: takes effect when Redis restarts.

**Hosted database** (instead of the `postgres` container): set `KNOWRIX_DATABASE_SSL_MODE=
verify-full` and `KNOWRIX_DATABASE_SSL_ROOT_CERT` (the provider's CA file, mounted into the
containers) in `.env.production.backend`, and the host and owner details for `migrate`.

## Database migrations

`migrate` runs before every start of the API and worker: `alembic upgrade head` as the database
owner, then `python -m app.db.app_role`, which creates or updates the `knowrix_app` role. That
role may read and change rows in every table, including tables later migrations add, and
nothing else: it cannot create, alter, drop or truncate tables or roles. If `migrate` fails, the
API and the worker do not start, so new code never runs against an old schema.

Rules for migrations, so a rollback stays possible:
- **Additive first** (expand, then contract): add new columns or tables in one release; remove
  old ones only in a later release, once no running version reads them. The previous image then
  works with the newer schema.
- Every migration has a working `downgrade()`, tested by the migration round-trip tests.

## Health checks

| Check | Where | Used by |
|---|---|---|
| `GET /api/v1/health` | liveness: the process answers; reports `version`, `environment` and `commit` | the image's `HEALTHCHECK` (every 15 s), the proxy, uptime monitors |
| `GET /api/v1/health/ready` | readiness: the database and Redis answer within 2 s | the smoke test, a load balancer |
| `pg_isready`, `redis-cli ping` | the database and Redis | Compose (`depends_on: service_healthy`) |
| `celery inspect ping` | the worker answers its queue | Compose (every 30 s) |

`docker compose -f docker-compose.prod.yml --env-file .env.production ps` shows each service's
health. `restart: unless-stopped` restarts a crashed container; Docker marks a container
unhealthy after 3 failed checks.

## Logging

Every process writes one JSON object per line to standard output, with the time, level, logger,
message, request ID and trace ID. Docker keeps at most 5 × 10 MB per container and rotates
them.

```
docker compose -f docker-compose.prod.yml --env-file .env.production logs --since 1h api worker
```

Never logged (enforced since Phase 2 and checked again in Phase 18): passwords, tokens, API
keys, document text, questions and answers. Errors log only their type; every 500 response
carries a request ID that finds the matching log line.

## Monitoring

```
docker compose -f docker-compose.prod.yml --env-file .env.production --profile observability up -d
```

In `.env.production` set `PROD_TRACING_EXPORTER=otlp` and
`PROD_METRICS_OTLP_ENDPOINT=http://prometheus:9090/api/v1/otlp/v1/metrics`. Then on the
server: Grafana `http://127.0.0.1:3001` (user `admin`, password `PROD_GRAFANA_ADMIN_PASSWORD`, the
"Knowrix overview" dashboard), Prometheus and its alerts `http://127.0.0.1:9091/alerts`, Jaeger
traces `http://127.0.0.1:16687`. All three listen only on the server itself; reach them through
an SSH tunnel (`ssh -L 3001:127.0.0.1:3001 server`). Alerts (observability/prometheus/alerts.yml): API down, error rate, slow
answers, a dependency down, dead-lettered jobs, the queue backing up, spending.

## Backups

```
sh deploy/backup.sh /srv/knowrix-backups
```

Writes `knowrix-<UTC time>.dump` (all database data, `pg_dump` custom format) and
`uploads-<UTC time>.tar.gz` (the stored files). Both are checked after writing (`pg_restore
--list`, `gzip -t`); a failed check leaves only a `.partial` file and exits with an error. Redis
is not backed up: the jobs are in PostgreSQL and the worker sends unfinished ones again.

**Schedule it** daily, and copy the folder to another machine or storage:
```
# crontab -e   (03:15 every night, keep 14 days)
15 3 * * * cd /srv/knowrix && BACKUP_KEEP_DAYS=14 sh deploy/backup.sh /srv/knowrix-backups >> /var/log/knowrix-backup.log 2>&1
```
`BACKUP_KEEP_DAYS` removes only this script's own files older than that. The backups contain
every user's documents and account data: keep them encrypted and access-controlled wherever
they are copied.

**Restore** (stops the API and the worker, replaces the database contents, puts the files back,
starts them again; `--yes` is required):
```
sh deploy/restore.sh --yes /srv/knowrix-backups/knowrix-<time>.dump /srv/knowrix-backups/uploads-<time>.tar.gz
```
Tested 2026-12-23: a document deleted after the backup came back and was searchable, an account
created after the backup was gone, the app role kept its rights; the restore took 16 to 20 s.
Practise a restore regularly; a backup that has never been restored is not a backup yet.

## Updating to a new version

1. `sh deploy/backup.sh /srv/knowrix-backups`
2. `git pull` (or check out the release), then build it under a new tag:
   ```
   export PROD_IMAGE_TAG=$(git rev-parse --short=12 HEAD)
   GIT_COMMIT=$PROD_IMAGE_TAG docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build --wait
   ```
   and set the same `PROD_IMAGE_TAG` in `.env.production`, so a later `up` keeps this version.
3. `python3 deploy/smoke_test.py http://127.0.0.1:8080`, and `curl -s
   http://127.0.0.1:8080/api/v1/health` shows the new `commit`.

The API is unavailable for a few seconds while its container is replaced (one container; see
KNOWN_ISSUES KI-089). Jobs in progress are retried by the new worker.

## Rolling back

Every release keeps its image under its own tag, so the previous version is one command away:

1. Set `PROD_IMAGE_TAG` in `.env.production` back to the previous tag (`docker images
   knowrix-backend` and `docker images knowrix-web` list them; both images share the tag).
2. `docker compose -f docker-compose.prod.yml --env-file .env.production up -d --wait`
3. Check `/api/v1/health` shows the previous `commit`, and run the smoke test.

Tested 2026-12-23: v1 → v2 → v1, the rollback took 14 s and `/health` showed the old commit.

If the release you are leaving added a migration, the old image usually still works (additive
migrations). If it does not:
- **Undo the migration** with the *newer* image before switching: `docker compose ... run --rm
  migrate alembic downgrade -1` (tested: `da1f4036589e` down and up again); or
- **Restore** the backup taken before the update (step 1 of updating). Data written since then
  is lost, so prefer the downgrade.

## Security checklist for a server

- [ ] The API port stays bound to `127.0.0.1`; only the proxy's 80 and 443 are open in the
      firewall (plus SSH, ideally key-only).
- [ ] `.env.production` and the backup folder are readable by the deploying user only.
- [ ] Backups run daily, are copied off the server, and a restore has been practised.
- [ ] The host and Docker get security updates; rebuild the image monthly (and when CI's weekly
      dependency audit or `docker scout cves` reports a fixable problem) to pick up fixed
      packages.
- [ ] `PROD_CORS_ORIGINS` names only the real frontend.
- [ ] Monitoring is reachable only through SSH tunnels.

## A free public address from this PC (Cloudflare quick tunnel)

The production stack on this PC can be reached from the internet, free and without an account,
through a Cloudflare quick tunnel (TD-097). First make sign-up invite-only and cap spending:

1. `backend\scripts\set_invite_code.ps1`: saves `PROD_REGISTRATION_INVITE_CODE` in
   `.env.production` without showing it; people need this code to create an account.
2. `PROD_CHAT_DAILY_SPEND_LIMIT_USD=0.25` in `.env.production`: what each account may spend on
   answers per day.
3. Start the stack with the tunnel:
   `docker compose -f docker-compose.prod.yml --env-file .env.production --profile tunnel up -d --wait`
4. The address is in the tunnel's log:
   `docker compose -f docker-compose.prod.yml --env-file .env.production logs tunnel | Select-String trycloudflare`
   A new address takes a minute or two to be reachable.

Limits: the site is online only while this PC and Docker are running, and the address changes
whenever the tunnel restarts (a fixed name needs a Cloudflare account and a domain). Stop it with
`docker compose -f docker-compose.prod.yml --env-file .env.production stop tunnel`.

## A fixed address on Vercel

Vercel's free plan serves the built pages at a fixed address, **https://knowrix-woad.vercel.app**
(`knowrix.vercel.app` belongs to someone else), and forwards every `/api` request to this PC's
tunnel, so visitors keep one address and the session cookie stays first-party (TD-099). The
server still runs on this PC: the site works while the PC and Docker run.

- Once: `npx vercel login` (approve in the browser).
- Publish, and again whenever the tunnel restarts (its hidden address changes):
  `python deploy/vercel/deploy.py --project knowrix`
- The tunnel's address goes only into the deployed configuration, never into the repository.

## A free demo on Hugging Face Spaces

Note (2026-12-28): Hugging Face now requires a paid plan (PRO) for Docker Spaces; free accounts
can create only static Spaces. The files in `deploy/huggingface/` work on a PRO account.

For a public demo without a server: one container on Hugging Face's free CPU hardware (2 cores,
16 GB) runs nginx, the API, the worker and a private Redis; the database is a free Neon
PostgreSQL (pgvector included). The files are in `deploy/huggingface/` (TD-096).

1. **Neon** (neon.tech): create a project, then copy its *direct* connection string (not the
   pooled one): `postgresql://owner:password@ep-….neon.tech/neondb?sslmode=require`.
2. **Hugging Face** (huggingface.co): create a Space, SDK **Docker**, hardware **CPU basic
   (free)**. Under *Settings > Variables and secrets* add the secrets:
   - `DATABASE_URL`: the Neon connection string;
   - `INVITE_CODE`: a phrase of your choice; sign-up needs it (invite-only);
   - `ANTHROPIC_API_KEY`: optional, for written answers;
   - `JWT_SECRET`: optional; without it, everyone signs in again after a restart.
3. Create a write access token (*Settings > Access Tokens*), then push:
   `python deploy/huggingface/publish.py --push <user>/<space>`. Git Credential Manager asks
   for your username and the token in its own window.
4. Open `https://<user>-<space>.hf.space` (the direct address: the page on huggingface.co shows
   the Space in a frame, which Knowrix's security headers refuse).

What differs from the server stack: the container keeps nothing on disk, so uploaded files are
lost when the Space restarts (their text and pieces stay in the database); the Space sleeps
after 48 hours without visitors and wakes in about a minute; each account may spend at most
$0.25 a day on answers and store 20 MB; the app's database role gets a new password on every
start.

## Troubleshooting

| Symptom | Look at |
|---|---|
| `up --wait` fails | `docker compose ... ps -a`, then `logs migrate` (schema), `logs api` (settings: the startup error lists every unsafe setting) |
| `unsafe for production: ...` | the listed settings in `.env.production` |
| Readiness 503 | `logs postgres redis`; the response names the failing check |
| Uploads stay `processing` | `logs worker`; `GET /api/v1/jobs` (administrator) shows retries and dead letters |
| Answers 503 `service_unavailable` | `PROD_ANTHROPIC_API_KEY` in `.env.production`, then `up -d` |
| 429 for everyone behind the proxy | the proxy must send `X-Forwarded-For`; the API port must be reached through the gateway |
