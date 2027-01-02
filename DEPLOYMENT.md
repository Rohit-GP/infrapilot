# InfraPilot Deployment Guide

This guide describes the deployment implemented by this repository. It is intended for a fresh local clone and uses Docker Compose for the backend services, Redis, and PostgreSQL. The React dashboard is run with Vite on the host because the repository does not contain a frontend Dockerfile or a frontend service in `docker-compose.yml`.

## 1. Overview

InfraPilot is an evidence-driven infrastructure diagnosis application. A React dashboard sends authenticated requests to a FastAPI orchestration service. The backend invokes the diagnostics engine, which runs probes and publishes evidence to Redis Streams. The LangGraph reasoning service consumes that evidence, creates a deterministic diagnosis, optionally enhances it with a cloud LLM, and writes the result to PostgreSQL for the dashboard to display.

## 2. Architecture

The deployed Compose services are `redis`, `postgres`, `backend-orchestration`, and `ai-reasoning`. The frontend is a separate Vite development server. No standalone diagnostics-engine container is deployed: the backend image installs the diagnostics dependencies and invokes the diagnostics source mounted at `/diagnostics-engine` as a subprocess. A standalone diagnostics Dockerfile exists, but the current Compose file does not use it.

```mermaid
flowchart LR
    UI[React dashboard\nVite :3000] -->|REST and WebSocket| API[FastAPI backend\n:8000]
    API -->|subprocess| PROBE[Diagnostics engine\ninside backend container]
    PROBE -->|XADD evidence| REDIS[Redis Streams\nredis:6379]
    REDIS -->|consumer group| AI[LangGraph reasoning\nai-reasoning]
    API -->|jobs and evidence| DB[(PostgreSQL\npostgres:5432)]
    AI -->|diagnosis and hypotheses| DB
    UI -->|poll completed results| API
```

### Service and port reference

| Compose service | Container name | Purpose | Host port |
| --- | --- | --- | ---: |
| `redis` | `agentic-noc-redis` | Redis Streams transport | `6379` |
| `postgres` | `agentic-noc-postgres` | Shared application database | `5432` |
| `backend-orchestration` | `agentic-noc-backend` | FastAPI API, auth, job lifecycle, WebSocket, probe trigger | `8000` |
| `ai-reasoning` | `agentic-noc-ai-reasoning` | Redis consumer and LangGraph workflow | none |
| Frontend host process | not a Compose service | React/Vite dashboard | `3000` |

Inside the Compose network, services use the names `redis` and `postgres`, not `localhost`.

### Execution model

- The backend uses synchronous SQLAlchemy database calls.
- FastAPI background tasks run probe execution after a job is created.
- The diagnostics engine uses a `ThreadPoolExecutor` to run probes concurrently.
- Approval records capture decisions. Approving does not execute any remediation.

## 3. Prerequisites

| Prerequisite | Version required by the repository |
| --- | --- |
| Git | No version specified in the repository |
| Docker Engine | No version specified in the repository |
| Docker Compose | The repository uses the Compose v2 command `docker compose`; no version is specified |
| Python | Dockerfiles use `python:3.12-slim`, so the container runtime is Python 3.12. Host Python is only needed for non-Docker development or tests |
| Node.js | `frontend/README.md` specifies Node.js 18+; `package.json` has no `engines` field |
| npm | Required by the frontend; no npm version is specified |
| PostgreSQL | Docker image `postgres:16-alpine` is used; no host installation is needed for Compose |
| Redis | Docker image `redis:7-alpine` is used; no host installation is needed for Compose |

The diagnostics images install Debian `iputils-ping` because the ping probe requires the `ping` executable. Docker must be able to build Linux-based images and publish the ports above.

## 4. Clone the Repository

The repository does not specify a public clone URL. Replace `<repository-url>` with the URL supplied by your project host:

```bash
git clone <repository-url>
cd agentic-noc
```

Run Docker Compose commands from this root directory.

## 5. Environment Configuration

### Create the local environment files

Do this before running Docker Compose. Skip a command if you already have that file, so you don't overwrite it.

Linux/macOS:

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
Copy-Item frontend/.env.example frontend/.env
```

- `.env` and `frontend/.env` are local files and are ignored by Git. You can confirm this with `git check-ignore -v .env frontend/.env`.
- `.env.example` and `frontend/.env.example` contain placeholders only.
- Never commit real passwords or API keys.

The root `.env.example` is a template for local, non-Compose runs. After copying it, check every value against the Compose notes below before starting containers.

### Host and Compose database URLs

The database hostname depends on where the service runs.

Host-run services:

```dotenv
DATABASE_URL=postgresql+psycopg2://postgres:your-password@localhost:5432/infrapilot
```

Docker Compose services:

```dotenv
DATABASE_URL=postgresql+psycopg2://postgres:your-password@postgres:5432/infrapilot
```

Inside a container, `localhost` refers to that container itself, not to PostgreSQL. The same rule applies to Redis: use `localhost` on the host and `redis` inside Compose.

### How Compose uses `.env`

Docker Compose reads the root `.env` to substitute `${VARIABLE}` references in `docker-compose.yml`. It does not automatically copy every variable into every container. A container receives a variable only if its service is configured to pass it, for example under `environment`.

A value in `.env` therefore has no effect if `docker-compose.yml` hard-codes that setting or does not list it. Candidates to set in the root `.env` are `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`, `JWT_SECRET_KEY`, `GROQ_API_KEY`, and `LLM_MODEL`. Check that each one is referenced in the Compose file.

### Compose deployment values

The current `docker-compose.yml` supplies these values to containers:

| Variable | Purpose | Required? | Current Compose value |
| --- | --- | --- | --- |
| `DATABASE_URL` | Backend and reasoning connection to PostgreSQL | Required | `postgresql+psycopg2://USERNAME:PASSWORD@postgres:5432/infrapilot` |
| `REDIS_HOST` | Redis hostname inside Compose | Required | `redis` |
| `JWT_SECRET_KEY` | Signs authentication tokens | Required; replace for anything beyond local testing | `replace_with_a_long_random_secret` |
| `DIAGNOSTICS_ENGINE_DIR` | Mounted diagnostics source path | Required by backend | `/diagnostics-engine` |
| `DIAGNOSTICS_ENGINE_PYTHON` | Python executable used by the backend subprocess | Required by backend | `python3` |
| `CORS_ORIGINS` | Allowed dashboard origins | Required for the dashboard | `http://localhost:5173,http://localhost:3000` |

PostgreSQL is initialized by Compose with `POSTGRES_USER=${POSTGRES_USER:-postgres}`, `POSTGRES_PASSWORD=${POSTGRES_PASSWORD:-change-me-local-dev}`, and `POSTGRES_DB=${POSTGRES_DB:-infrapilot}`. These are local development defaults; set your own in `.env`.

### Database password

The password in `POSTGRES_PASSWORD` and the password in `DATABASE_URL` must match:

```dotenv
POSTGRES_PASSWORD=choose-a-password
DATABASE_URL=postgresql+psycopg2://postgres:choose-a-password@postgres:5432/infrapilot
```

If you change the user or database name, update the URL to match. Percent-encode characters such as `@`, `:`, `/`, or `#` when they appear in the URL password.

PostgreSQL applies `POSTGRES_PASSWORD` only when it first initializes the data volume. Changing the variable later does not change the existing database password. To keep your data, change the password inside the running database. Open an interactive `psql` session:

```bash
docker compose exec postgres psql -U postgres
```

At the `psql` prompt, run the following, enter the new password twice, and exit with `\q`:

```text
\password postgres
```

Then update `POSTGRES_PASSWORD` and `DATABASE_URL` in `.env` and recreate the affected containers:

```bash
docker compose up -d
```

If the data can be discarded, you can reset instead.

> **Warning:** `docker compose down -v` permanently deletes all PostgreSQL data and Redis stream data, including users, targets, diagnosis jobs, evidence, hypotheses, recommendations, and approval decisions.

```bash
docker compose down -v
docker compose up -d
```

### Variables defined by application configuration

| Variable | Purpose | Required? | Default or safe example |
| --- | --- | --- | --- |
| `REDIS_HOST` | Redis host for diagnostics and reasoning | Required when not using the default | `localhost` outside Compose; `redis` in Compose |
| `REDIS_PORT` | Redis port | Optional | `6379` |
| `REDIS_STREAM` | Evidence stream name | Optional, but must match across services | `diagnostics:evidence` |
| `REDIS_CONSUMER_GROUP` | Reasoning consumer group | Optional, but must match | `reasoning-agents` |
| `REDIS_CONSUMER_NAME` | Reasoning consumer name | Optional | `reasoning-agent-1` |
| `REASONING_JOB_IDLE_TIMEOUT_S` | Idle time before an evidence set is processed | Optional | `15` |
| `REASONING_POLL_INTERVAL_S` | Redis polling interval | Optional | `1` |
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL | Required | See the host and Compose URLs above |
| `JWT_SECRET_KEY` | JWT signing key | Required; use a private random value | `replace-with-a-random-secret` |
| `JWT_ALGORITHM` | JWT signing algorithm | Optional | `HS256` |
| `JWT_EXPIRE_MINUTES` | Token lifetime | Optional | `60` |
| `DIAGNOSTICS_ENGINE_DIR` | Diagnostics project directory | Required by backend | `../diagnostics-engine` for host execution |
| `DIAGNOSTICS_ENGINE_PYTHON` | Diagnostics Python executable | Optional | `python3` |
| `DIAGNOSTICS_ENGINE_TIMEOUT_S` | Maximum probe subprocess duration | Optional | `60` |
| `CORS_ORIGINS` | Comma-separated frontend origins | Optional | `http://localhost:3000` |
| `GROQ_API_KEY` | Optional Groq cloud LLM credential | Optional | Leave empty for deterministic diagnosis |
| `LLM_MODEL` | Groq model name | Optional | `llama-3.3-70b-versatile` |
| `LLM_MAX_TOKENS` | Maximum LLM response tokens | Optional | `1024` |
| `LLM_TIMEOUT_S` | LLM request timeout | Optional | `30` |
| `VITE_API_URL` | FastAPI base URL used by the frontend | Required if backend is not at the default | `http://127.0.0.1:8000` |

### Frontend environment

`frontend/.env` should contain:

```dotenv
VITE_API_URL=http://127.0.0.1:8000
```

- The frontend derives its WebSocket URL from `VITE_API_URL`.
- The frontend README mentions `VITE_API_BASE_URL` and `VITE_WS_BASE_URL`, but the current source does not read either one.
- The frontend is started separately from Compose, and Vite serves it on port `3000`.

### Secret handling and rotation

Rotate any API key or secret that has been shared in chat, shown in a screenshot, pasted into source, committed, or used in a public environment. Removing it from a file does not make it safe again. Do not put example values that resemble real credentials in documentation.

### Preflight configuration check

Validate the Compose configuration without printing it:

```bash
docker compose config --quiet
```

No output means the configuration is valid. Running `docker compose config` without `--quiet` shows the substituted values, which is useful for confirming your `.env` settings, but it prints secrets. Never paste that output into logs, tickets, screenshots, or documentation.

## 6. Python Dependencies

Docker installs service dependencies during image builds. A normal Docker deployment does not require `pip install` on the host.

### `backend-orchestration/requirements.txt`

`fastapi==0.115.6`, `uvicorn[standard]==0.32.1`, `python-multipart==0.0.19`, `websockets==13.1`, `sqlalchemy==2.0.36`, `psycopg2-binary==2.9.10`, `bcrypt==4.2.1`, `pyjwt==2.10.1`, `python-dotenv==1.0.1`, `pydantic==2.10.3`, `email-validator==2.2.0`, `pytest==8.3.2`, and `httpx==0.28.1`.

### `ai-reasoning/requirements.txt`

`redis==5.0.8`, `python-dotenv==1.0.1`, `langgraph==1.2.11`, `sqlalchemy==2.0.36`, `psycopg2-binary==2.9.10`, `groq==0.13.0`, and `pytest==8.3.2`.

### `diagnostics-engine/requirements.txt`

`dnspython==2.6.1`, `redis==5.0.8`, `python-dotenv==1.0.1`, `pytest==8.3.2`, `requests>=2.31.0`, and `psutil>=5.9.0`.

### `backend-orchestration/diagnostics-engine-requirements.txt`

This additional manifest is installed by the backend Dockerfile so it can run the mounted diagnostics source: `dnspython==2.6.1`, `redis==5.0.8`, `python-dotenv==1.0.1`, `pytest==8.3.2`, `requests>=2.31.0`, and `psutil>=5.9.0`.

The backend image installs both its own requirements and the diagnostics requirements. The standalone diagnostics Dockerfile installs `diagnostics-engine/requirements.txt`.

## 7. Frontend Dependencies

`frontend/package.json` defines these dependencies:

| Dependency | Version constraint | Type |
| --- | --- | --- |
| `react` | `^18.3.1` | runtime |
| `react-dom` | `^18.3.1` | runtime |
| `lucide-react` | `^0.468.0` | runtime |
| `@vitejs/plugin-react` | `^4.3.4` | development |
| `vite` | `^6.0.5` | development |

The repository contains `frontend/package-lock.json`; use `npm ci` for a lockfile-based install. Dependencies are not installed by Docker because there is no frontend Dockerfile:

```bash
cd frontend
npm ci
npm run build
```

## 8. Docker Deployment

Create the environment files first (section 5). Then, from the repository root:

```bash
docker compose config --quiet
docker compose build
docker compose up -d
```

Startup order is Redis and PostgreSQL first, then the backend and reasoning services after both dependency health checks pass. The diagnostics engine starts only when the backend receives a diagnosis request.

Check status and logs:

```bash
docker compose ps
docker compose logs
docker compose logs -f backend-orchestration
docker compose logs -f ai-reasoning
docker compose logs -f redis
docker compose logs -f postgres
docker compose restart
```

Start the dashboard separately:

```bash
cd frontend
npm ci
npm run dev
```

Open the URL printed by Vite, normally `http://localhost:3000`.

## 9. Database Setup

PostgreSQL uses the official `postgres:16-alpine` image and the named volume `postgres-data`. It is the durable store for jobs, evidence, diagnoses, hypotheses, recommendations, and approval decisions.

There are no Alembic files, migration directory, SQL initialization scripts, seed scripts, or separate database setup command. On backend startup, SQLAlchemy `Base.metadata.create_all()` creates missing tables and the backend adds `users.session_version` when necessary. This is prototype-style schema bootstrap, not a migration system. Stale schemas need manual changes or a clean reset.

> **Warning:** A clean reset uses `docker compose down -v`, which permanently deletes all application data and Redis stream data. See section 17.

Verify PostgreSQL:

```bash
docker compose exec postgres pg_isready -U postgres -d infrapilot
docker compose exec postgres psql -U postgres -d infrapilot -c "\dt"
```

## 10. Redis Setup

Redis is the evidence transport. It runs as `redis:7-alpine` with append-only persistence and named volume `redis-data`. The diagnostics publisher and reasoning consumer use:

```text
host: redis        # inside Compose
port: 6379
stream: diagnostics:evidence
group: reasoning-agents
```

The publisher and consumer create the stream and consumer group idempotently.

### Consumer restarts

- Stream messages are persisted according to the Redis persistence configuration.
- The reasoning consumer holds its accumulated evidence-processing state in memory.
- Restarting the consumer loses that in-memory state.
- `XACK` marks a message as consumed by the group. It does not rebuild incomplete job state after a restart.

Avoid restarting `ai-reasoning` while jobs are being processed.

Verify Redis:

```bash
docker compose exec redis redis-cli ping
docker compose exec redis redis-cli XINFO STREAM diagnostics:evidence
```

`XINFO STREAM` may report that the stream does not exist until the first diagnosis publishes evidence.

## 11. LLM Configuration

The optional cloud enhancement uses `GROQ_API_KEY` and the `groq` package. The final diagnosis agent always creates a deterministic diagnosis from validated evidence first. If no key is configured, or the cloud call fails, the code keeps the deterministic diagnosis.

**The current Compose file does not pass `GROQ_API_KEY` to `ai-reasoning`.** Adding the key to the root `.env` is not enough on its own, so Groq enhancement stays disabled.

To enable it, create `docker-compose.override.yml` in the repository root. This file is not currently in the repository. Compose automatically loads it alongside `docker-compose.yml` when you run `docker compose` without `-f`. Deployments without it use deterministic diagnosis.

```yaml
services:
  ai-reasoning:
    environment:
      GROQ_API_KEY: ${GROQ_API_KEY:-}
      LLM_MODEL: ${LLM_MODEL:-llama-3.3-70b-versatile}
      LLM_MAX_TOKENS: ${LLM_MAX_TOKENS:-1024}
      LLM_TIMEOUT_S: ${LLM_TIMEOUT_S:-30}
```

Put the real key only in the root `.env` (or another secret mechanism), never in a Compose file:

```dotenv
GROQ_API_KEY=
LLM_MODEL=llama-3.3-70b-versatile
```

Fill in `GROQ_API_KEY` only if you are enabling the override. Replace any placeholder copied from `.env.example` with a real key, or leave the value empty. A fake key causes the LLM call to fail before the deterministic diagnosis is used.

Apply the change:

```bash
docker compose up -d ai-reasoning
```

This recreates the container with the new environment values. A rebuild is not required; adding `--build` is harmless and also picks up any pending image changes.

The required Groq account and model availability are not specified in the repository.

## 12. Start InfraPilot

```bash
git clone <repository-url>
cd agentic-noc
```

Create and edit the environment files as described in section 5, then:

```bash
docker compose build
docker compose up -d
docker compose ps
```

In another terminal:

```bash
cd agentic-noc/frontend
npm ci
npm run dev
```

Browse to `http://localhost:3000`. The API is at `http://localhost:8000`.

## 13. Verify Deployment

Check all services and dependencies:

```bash
docker compose ps
docker compose exec redis redis-cli ping
docker compose exec postgres pg_isready -U postgres -d infrapilot
curl http://localhost:8000/health
```

The expected backend response is `{"status":"ok"}`. API docs are at `http://localhost:8000/docs`; ReDoc is at `http://localhost:8000/redoc`. Open `http://localhost:3000` to confirm the dashboard loads.

The diagnostics engine is not a continuously running service. It is launched by the backend for each job. Check `docker compose logs backend-orchestration` after starting a diagnosis. Check `docker compose logs ai-reasoning` for a line showing the Redis consumer listening on `diagnostics:evidence` and `reasoning-agents`, followed by evidence receipt and workflow output.

There is no separate LLM health endpoint. A cloud key is optional; deterministic diagnosis is the expected result when it is absent.

## 14. Run an End-to-End Diagnosis

1. Start Compose and the frontend.
2. Open `http://localhost:3000`.
3. Select **Register** and create a local account. Use a password of at least 8 characters and the normal `USER` role.
4. Sign in.
5. Start a new diagnosis and enter `example.com`.
6. Select **Run Diagnosis** and keep the diagnosis page open.

The dashboard creates the target automatically if it does not exist, then submits a job. The complete flow is:

```text
React dashboard
  -> POST /api/targets and POST /api/diagnosis-jobs
  -> FastAPI creates QUEUED job and starts a background task
  -> backend runs diagnostics-engine with --publish
  -> evidence is stored in PostgreSQL and published to diagnostics:evidence
  -> ai-reasoning consumes evidence through reasoning-agents
  -> LangGraph computes a diagnosis and writes COMPLETED data to PostgreSQL
  -> dashboard detects the final state by REST polling and displays the result
```

The normal job states are `QUEUED`, `RUNNING`, `AWAITING_DIAGNOSIS`, and `COMPLETED`.

### How status updates reach the dashboard

- The backend sends the current job status immediately when a WebSocket connects.
- It may also broadcast the current status after the probe background task finishes. It does not send a separate notification for each lifecycle transition.
- `ai-reasoning` writes `COMPLETED` directly to PostgreSQL, so do not rely on the WebSocket to report it.
- The frontend also polls the REST API every four seconds, which is how it detects the final `COMPLETED` or `FAILED` state.

Individual probe failures are valid evidence and do not necessarily mean the job failed. A completed result should show evidence, hypotheses, confidence, a root cause, and recommendations. The reasoning consumer may wait approximately 15 seconds after the last event when an incomplete subset of probe types is used.

## 15. Troubleshooting

### Containers do not start

Run `docker compose ps` and inspect the service:

```bash
docker compose logs backend-orchestration
docker compose logs ai-reasoning
```

Rebuild after dependency or Dockerfile changes with `docker compose build --no-cache`.

### A port is already in use

Compose publishes `6379`, `5432`, and `8000`; Vite uses `3000`. Stop the conflicting process or change the host-side mapping and update `frontend/.env` and `CORS_ORIGINS`. Alternate production mappings are not specified in the repository.

### PostgreSQL connection failure

Confirm PostgreSQL is healthy:

```bash
docker compose exec postgres pg_isready -U postgres -d infrapilot
```

Then check:

- Inside Compose, `DATABASE_URL` uses host `postgres`. Host-run services use `localhost`.
- The password in `DATABASE_URL` matches the password the database actually has.
- If you changed `POSTGRES_PASSWORD` after the first start, see "Database password" in section 5.

### Redis connection failure

Run `docker compose exec redis redis-cli ping` and `docker compose logs redis`. Inside Compose, `REDIS_HOST` must be `redis`, not `localhost`. Keep the stream and consumer group names identical between publisher and consumer.

### Frontend cannot reach the backend

Ensure `frontend/.env` contains the source-supported name:

```dotenv
VITE_API_URL=http://127.0.0.1:8000
```

Restart Vite after changing environment files. Confirm `http://localhost:8000/health` works and that `CORS_ORIGINS` includes the dashboard origin.

### A job remains `AWAITING_DIAGNOSIS`

The backend has collected evidence, but the reasoning consumer has not completed the workflow. Check:

```bash
docker compose logs -f ai-reasoning
docker compose exec redis redis-cli XINFO STREAM diagnostics:evidence
```

Verify that the reasoning container can reach both `redis` and `postgres`. A job can remain pending when the reasoning service is stopped, cannot consume the stream, or was restarted while holding that job's evidence in memory. In the last case, run a new diagnosis.

### Diagnostics produces no evidence or the job is `FAILED`

Inspect backend logs. The backend invokes `python -m src.main` from `/diagnostics-engine`; diagnostics dependencies are installed in the backend image and `iputils-ping` is installed. Rebuild the backend image if requirements or the Dockerfile changed. Probe-level failures are expected findings; a timeout, invalid JSON, or subprocess failure is a pipeline failure.

### LLM calls fail

The LLM layer is optional. Check that the override in section 11 passes `GROQ_API_KEY` to `ai-reasoning` and that the configured model is available. The deterministic diagnosis should remain available when the LLM is unavailable.

### Tables are missing or stale

The backend creates missing tables at startup, but the project has no migration tool. For a clean local reset, remove the volumes as described in section 17. This deletes all stored application data.

## 16. Useful Docker Commands

| Command | Purpose |
| --- | --- |
| `docker compose build` | Build or rebuild service images |
| `docker compose up -d` | Start services in the background |
| `docker compose up -d --build` | Build and start |
| `docker compose ps` | Show service state and health |
| `docker compose logs` | Show logs for all services |
| `docker compose logs -f <service>` | Follow one service's logs |
| `docker compose restart <service>` | Restart one service without applying configuration changes |
| `docker compose restart` | Restart all services without applying configuration changes |
| `docker compose stop` | Stop containers without removing them |
| `docker compose down` | Stop and remove containers and network |
| `docker compose config --quiet` | Validate Compose configuration without printing values |
| `docker compose exec redis redis-cli ping` | Test Redis |
| `docker compose exec postgres pg_isready -U postgres -d infrapilot` | Test PostgreSQL |

## 17. Stopping and Removing InfraPilot

To stop services while retaining volumes:

```bash
docker compose stop
```

To stop and remove containers and the network:

```bash
docker compose down
```

For a clean reset, including named volumes:

```bash
docker compose down -v
```

The `-v` form deletes `postgres-data` and `redis-data`. Removing `postgres-data` permanently deletes users, targets, diagnosis jobs, evidence, hypotheses, recommendations, and approval records. Use it only when that data can be discarded.

## 18. Deployment Checklist

- [ ] Repository cloned; the repository URL was supplied separately because it is not specified here
- [ ] Docker and Docker Compose installed
- [ ] Node.js 18+ and npm installed for the dashboard
- [ ] Host ports `3000`, `5432`, `6379`, and `8000` are available
- [ ] Root `.env` created
- [ ] `frontend/.env` created and contains `VITE_API_URL`
- [ ] `POSTGRES_PASSWORD` matches the password in `DATABASE_URL`
- [ ] Compose `DATABASE_URL` uses host `postgres`
- [ ] Host-run `DATABASE_URL` uses host `localhost`
- [ ] `JWT_SECRET_KEY` replaced with a private random value, and confirmed to reach the backend
- [ ] If LLM enhancement is enabled, `docker-compose.override.yml` passes the Groq variables to `ai-reasoning`, and the real key is kept out of Git
- [ ] `.env` files are ignored by Git and not committed
- [ ] No real key appears in logs or screenshots
- [ ] `docker compose config --quiet` passes
- [ ] Compose images built successfully
- [ ] Redis and PostgreSQL report healthy
- [ ] Backend responds at `http://localhost:8000/health`
- [ ] Frontend is accessible at `http://localhost:3000`
- [ ] A local user account was registered and login works
- [ ] An `example.com` diagnosis reached `COMPLETED`
- [ ] Evidence, hypotheses, confidence, root cause, and recommendations are visible in the dashboard