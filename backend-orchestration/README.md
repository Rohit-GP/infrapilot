# Backend Orchestration (FastAPI)

The **Backend Orchestration** service is the coordination layer of **InfraPilot**. It owns the diagnosis job lifecycle, the REST API, job status over WebSocket, JWT authentication and authorization, and the record of human approval decisions.

It does **not** run probe logic itself or reason about evidence. It starts the Diagnostics Engine, records the evidence, and serves what is in PostgreSQL to the frontend.

> **Security warning (prototype):** public registration accepts `role: USER|ADMIN` without any administrator check, so anyone who can reach the API can create an admin account and use the approval gate. Do not expose this service to untrusted networks. The recommended fix is to force `USER` at registration and let only an existing admin change roles.

## Role in the InfraPilot Architecture

```text
        React Frontend
              │ REST + WebSocket
              ▼
   Backend Orchestration (FastAPI)  ── read/write ──┐
              │ starts subprocess                   │
              ▼                                     │
      Diagnostics Engine                            │
              │ publishes evidence                  ▼
        Redis Streams ──► AI Reasoning ──────► PostgreSQL
                          (LangGraph)   writes diagnosis
```

The backend starts the probes and records the evidence. Redis and LangGraph then process it, and the AI service writes the diagnosis to PostgreSQL. The backend does not wait for the AI service.

## Responsibilities

The backend **owns**:

* Authentication and authorization (JWT, bcrypt password hashing)
* Target management
* Job creation and the probe stage of the `DiagnosisJob` lifecycle
* Running the Diagnostics Engine as a subprocess
* Persisting the evidence collected from that subprocess
* Job status over WebSocket
* Recording approval decisions
* The REST API used by the frontend

Persistence is shared. **AI Reasoning** writes the final status, root cause, aggregate confidence, hypotheses, recommendations, and hypothesis–evidence links to the same database.

The backend does **not** calculate the diagnosis or implement the dashboard.

## Job Lifecycle

```text
QUEUED ──► RUNNING ──► AWAITING_DIAGNOSIS ──► COMPLETED
              └──► FAILED
```

| Status | Meaning | Set by |
| --- | --- | --- |
| `QUEUED` | Job created, not started | Backend |
| `RUNNING` | Probes are executing | Backend |
| `AWAITING_DIAGNOSIS` | Evidence collected, waiting for reasoning | Backend |
| `COMPLETED` | Diagnosis written | AI Reasoning |
| `FAILED` | Pipeline execution failed | Backend |

A probe that reports `FAILED` or `ERROR` is ordinary evidence and does not fail the job. The job becomes `FAILED` when the diagnostics subprocess times out or cannot produce valid evidence.

### Background execution

Probe execution runs through FastAPI `BackgroundTasks` as a synchronous callable in a worker thread. HTTP and WebSocket handling are asynchronous. Database access uses synchronous SQLAlchemy, not `asyncpg`.

## Modules

```text
src/
├── core/
│   ├── config.py            # environment-driven settings
│   ├── database.py          # SQLAlchemy engine/session
│   └── security.py          # bcrypt hashing + JWT
├── models/                  # SQLAlchemy ORM models
├── schemas/                 # Pydantic request/response models
├── services/
│   ├── auth_service.py
│   ├── job_service.py       # DiagnosisJob lifecycle
│   ├── approval_service.py  # approval decisions
│   └── probe_trigger.py     # runs diagnostics-engine as a subprocess
├── api/
│   ├── auth.py
│   ├── deps.py
│   ├── targets.py
│   ├── diagnosis_jobs.py
│   ├── approvals.py
│   └── users.py
├── websocket/
│   └── job_status.py        # /ws/jobs/{job_id}
└── main.py
```

## Data Model

Seven logical entities from the project's class diagram are stored in eight tables.

| Table | Purpose |
| --- | --- |
| `User` | Accounts and authentication |
| `Target` | Hostname or IP registered for diagnosis |
| `DiagnosisJob` | One diagnostic run: status, root cause, aggregate confidence |
| `Evidence` | Probe results: type, result, status, latency, confidence |
| `Hypothesis` | Ranked candidate root cause with confidence and explanation |
| `HypothesisEvidence` | Links hypotheses to supporting evidence |
| `JobRecommendation` | One row per recommendation |
| `ApprovalDecision` | Approve/reject decisions |

`JobRecommendation` is a normalization table rather than a separate logical entity (see `docs/backend.md` §5.1).

## API

| Documentation or check | URL |
| --- | --- |
| Swagger UI | `http://localhost:8000/docs` |
| ReDoc | `http://localhost:8000/redoc` |
| Health (`{"status":"ok"}`) | `http://localhost:8000/health` |

### Routes

| Route | Notes |
| --- | --- |
| `/api/auth` | Registration, login, logout, current user (`/api/auth/me`) |
| `/api/users` | Update own profile; admins list users and change roles |
| `GET /api/targets` | List targets |
| `POST /api/targets` | Create a target |
| `GET /api/targets/{target_id}` | View a target |
| `POST /api/diagnosis-jobs` | Start a diagnosis |
| `GET /api/diagnosis-jobs` | Admin only |
| `GET /api/diagnosis-jobs/user/{user_id}` | Owner or admin |
| `/api/diagnosis-jobs/{job_id}` | Job status and results |
| `/api/diagnosis-jobs/{job_id}/evidence` | Evidence |
| `/api/diagnosis-jobs/{job_id}/hypotheses` | Hypotheses |
| `/api/diagnosis-jobs/{job_id}/approval` | Approval decision |

The backend stores no event timeline. The frontend synthesizes one from job status.

### Starting a diagnosis

```json
{
  "target_id": 1,
  "probes": null,
  "ports": null,
  "http_url": null
}
```

When `http_url` is omitted, the probe trigger supplies `https://<target_identifier>`.

### Using Swagger's Authorize button

`/api/auth/login` takes a JSON body, not the OAuth2 form that `OAuth2PasswordBearer` expects, so **Authorize** cannot log in directly. Call login with **Try it out**, then paste the returned token into **Authorize**.

## WebSocket

```text
ws://localhost:8000/ws/jobs/{job_id}?token=<JWT>
```

The connection requires a valid JWT and an existing job, and the user must be its owner or an `ADMIN`.

* The current status is sent as soon as a client connects.
* One broadcast is made when the probe task finishes, with `AWAITING_DIAGNOSIS` or `FAILED`.
* `COMPLETED` is written by AI Reasoning and is not broadcast. The frontend detects it by polling every four seconds.

An already-open WebSocket is not closed immediately when the user logs out. The token in the URL can also appear in access logs.

## Approval Gate

An administrator records `APPROVED` or `REJECTED`, the remediation text, their user ID, and a timestamp. This makes no infrastructure change and does not change the job status. No automatic remediation follows.

## Tests

```bash
cd backend-orchestration
pytest tests -v
```

## Quickstart (local, without Docker)

PostgreSQL and Redis must be running, and the AI reasoning service must be run separately for jobs to complete. Tables are created on startup.

Linux/macOS:

```bash
cd backend-orchestration
pip install -r requirements.txt
pip install -r diagnostics-engine-requirements.txt

export DATABASE_URL=postgresql+psycopg2://USERNAME:PASSWORD@localhost:5432/infrapilot
export JWT_SECRET_KEY=your_local_secret_here
export DIAGNOSTICS_ENGINE_DIR=../diagnostics-engine
export DIAGNOSTICS_ENGINE_PYTHON=python3

uvicorn src.main:app --reload
```

Windows PowerShell:

```powershell
cd backend-orchestration
pip install -r requirements.txt
pip install -r diagnostics-engine-requirements.txt

$env:DATABASE_URL = "postgresql+psycopg2://USERNAME:PASSWORD@localhost:5432/infrapilot"
$env:JWT_SECRET_KEY = "your_local_secret_here"
$env:DIAGNOSTICS_ENGINE_DIR = "../diagnostics-engine"
$env:DIAGNOSTICS_ENGINE_PYTHON = "python"

uvicorn src.main:app --reload
```

## Quickstart (Docker Compose)

From the repository root:

```bash
docker compose up --build
```

* Redis, PostgreSQL, the backend, and AI reasoning start. The frontend is not included.
* The diagnostics source is mounted at `/diagnostics-engine`, and its dependencies are installed in the backend image. The standalone diagnostics Dockerfile is not used.
* Groq variables are not passed to the AI container unless you configure them. See `DEPLOYMENT.md`.

## Environment Variables

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection |
| `JWT_SECRET_KEY` | JWT signing key |
| `JWT_ALGORITHM` | JWT algorithm, default `HS256` |
| `JWT_EXPIRE_MINUTES` | Token lifetime |
| `DIAGNOSTICS_ENGINE_DIR` | Diagnostics source path |
| `DIAGNOSTICS_ENGINE_PYTHON` | Diagnostics interpreter |
| `DIAGNOSTICS_ENGINE_TIMEOUT_S` | Subprocess timeout |
| `CORS_ORIGINS` | Allowed frontend origins, comma-separated |

`.env` uses `NAME=value` lines; see `.env.example` at the repository root. Never commit `.env`.

## Known Limitations

* Public registration allows choosing the `ADMIN` role (see the warning above).
* Logout does not immediately close open WebSockets.
* Only the probe stage is broadcast; completion relies on polling.
* `job_id` and `evidence_id` are UUIDs rather than the class diagram's `Long` (see `src/models/diagnosis_job.py`).
* There are no Alembic migrations. `create_all()` creates missing tables only, so new columns or constraints on existing tables need manual SQL or a reset. **`docker compose down -v` deletes all data.**

## Implementation Status

* [x] JWT authentication and authorization
* [x] Target management
* [x] Job lifecycle
* [x] Diagnostics Engine subprocess invocation
* [x] PostgreSQL persistence (shared with AI Reasoning)
* [x] REST API
* [x] WebSocket JWT and job authorization
* [x] Approval decision records
* [ ] Restrict role selection at registration
* [ ] Production token revocation and connection lifecycle hardening
* [ ] Alembic migrations
* [x] Backend tests