# InfraPilot — Frontend

The **Frontend** is the operator-facing dashboard for **InfraPilot**, an agentic NOC (Network Operations Center) system for explainable infrastructure diagnosis. It is built with **React + Vite** and lets users start diagnoses, follow their progress, and review the resulting root cause, evidence, hypotheses, and recommendations.

The frontend is a presentation layer only. It does not run probes, reason about evidence, or persist diagnosis data. It talks to the **Backend Orchestration (FastAPI)** service over REST and WebSockets.

## Role in the InfraPilot Architecture

```text
      React Frontend
            │
            │ REST API calls + WebSocket updates
            ▼
 Backend Orchestration (FastAPI)
            │
            ▼
   Diagnostics Engine → Redis Streams → AI Reasoning (LangGraph)
            │
            ▼
        PostgreSQL
```

## Features

* **Diagnosis dashboard:** create a diagnosis job for a target and watch its progress.
* **Live status updates:** WebSocket updates with REST polling as a fallback.
* **Root cause and confidence:** the selected root cause and aggregate confidence as a percentage.
* **Evidence table:** available results from nine probe types: ping, DNS, port, HTTP, SSL, CPU, memory, disk, and service/log.
* **Hypotheses view:** ranked candidate root causes with supporting evidence links.
* **Recommendations panel:** evidence-backed next steps for the operator.
* **Job history:** browse and revisit past diagnoses.
* **Diagnosis timeline:** a view of pipeline progress synthesized from job status. The backend does not store a timestamped event log for it.
* **Approval gate (admins):** record a decision on a proposed remediation. Execution is manual.

## Project Structure

```text
frontend/
├── src/
│   ├── App.jsx                    # navigation, page selection, route guard
│   ├── main.jsx                   # entry point
│   ├── api/
│   │   ├── api.js                 # backend API and WebSocket calls
│   │   └── normalize.js           # maps backend data into UI-friendly shapes
│   ├── components/
│   │   ├── DiagnosisPage.jsx
│   │   ├── HistoryPage.jsx
│   │   ├── HomePage.jsx
│   │   ├── SettingsPage.jsx
│   │   ├── Login.jsx
│   │   ├── AgentExecution.jsx
│   │   ├── DiagnosisTimeline.jsx
│   │   ├── NextSteps.jsx
│   │   ├── StatCard.jsx
│   │   ├── Header.jsx
│   │   └── Sidebar.jsx
│   └── styles/
│       └── index.css
├── package.json
├── package-lock.json
├── vite.config.js
└── .env.example
```

## Routing

The frontend does not use React Router. `App.jsx` handles navigation with `window.location.pathname`, `pushState`, `replaceState`, and the `popstate` event.

| Path | Page |
| --- | --- |
| `/` | Home |
| `/diagnoses/new` | Start a diagnosis |
| `/diagnoses/:id` | Diagnosis details |
| `/history` | Diagnosis history |
| `/settings` | Profile and logout |
| `/settings/users` | User management (admins only) |

The route guard in `App.jsx` prevents regular users from viewing `/settings/users`.

## Getting Started

### Prerequisites

* Node.js 18+
* The Backend Orchestration service running and reachable, normally at `http://localhost:8000`

Docker Compose does not build or deploy the frontend. Run it separately with Vite.

### Install and run

From the repository root, on Linux/macOS:

```bash
cd frontend
cp .env.example .env
npm ci
npm run dev
```

Windows PowerShell:

```powershell
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

Skip the copy step if you already have a `.env` file, so you don't overwrite it. The dev server runs at `http://localhost:3000`, as configured in `vite.config.js`.

Use `npm ci` for a clean install from `package-lock.json`. Use `npm install` when you are changing dependencies.

### Environment configuration

`frontend/.env` needs one variable:

```dotenv
VITE_API_URL=http://127.0.0.1:8000
```

`api.js` derives the WebSocket URL from this value. Restart Vite after changing it.

The backend's `CORS_ORIGINS` must include the frontend's origin, such as `http://localhost:3000`.

## Available Scripts

| Command | Description |
| --- | --- |
| `npm run dev` | Start the Vite dev server with hot module reloading |
| `npm run build` | Create a production build |
| `npm run preview` | Serve the production build locally |

The preview server may use a different port from the dev server. If it does, add that origin to `CORS_ORIGINS`.

## Real-Time Behavior

Job statuses are `QUEUED → RUNNING → AWAITING_DIAGNOSIS → COMPLETED / FAILED`.

While a job is not in a final state, the dashboard:

1. Opens an authenticated WebSocket, passing the JWT as the `token` query parameter.
2. Polls the REST API every four seconds.
3. Closes the socket and stops polling once the job is `COMPLETED` or `FAILED`.

The backend sends the current status when a WebSocket connects and may broadcast it after the probe task finishes. The AI reasoning service writes `COMPLETED` directly to PostgreSQL, so the frontend receives no dedicated completion notification. **Polling is required to detect completion reliably.**

Because the token is part of the WebSocket URL, it can appear in server or proxy access logs. Treat those logs as sensitive.

## Authentication and Roles

* Registration and login are handled by FastAPI.
* The JWT is stored in `localStorage` as `access_token`.
* `/api/auth/me` validates the session and returns the user's role.
* An invalid or expired token returns the user to login.
* Logout calls `POST /api/auth/logout` to revoke the token, then clears local storage.

| Role | Access |
| --- | --- |
| Regular user | Their own diagnosis history |
| Admin | System-wide history, user management, and the approval gate |

## Approval Gate

Admins can submit `APPROVED` or `REJECTED` along with the remediation action text. The backend stores the decision and the proposed action. **Nothing is executed automatically.**

## Confidence Scales

Backend confidence fields use different scales. `normalize.js` converts each to a percentage.

| Field | Backend scale |
| --- | --- |
| Aggregate confidence | 0–1 |
| Hypothesis confidence | 0–1 |
| Evidence confidence | 0–100 |

## API Endpoints Used

| Path | Purpose |
| --- | --- |
| `/api/auth` | Registration, login, session check, logout |
| `/api/users` | User management |
| `/api/targets` | Diagnosis targets |
| `/api/diagnosis-jobs` | Create, list, and view jobs |
| `/api/diagnosis-jobs/:job_id/evidence` | Job evidence |
| `/api/diagnosis-jobs/:job_id/hypotheses` | Job hypotheses |
| `/api/diagnosis-jobs/:job_id/approval` | Approval decisions |
| `/ws/jobs/:job_id` | Job status WebSocket |

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Frontend cannot connect | The backend is running and `http://localhost:8000/health` responds |
| Requests go to the wrong address | `VITE_API_URL` is spelled correctly, and Vite was restarted after the change |
| CORS error | `CORS_ORIGINS` includes the exact origin shown in the browser |
| WebSocket rejected | The token is still valid and the signed-in user may view that job |
| Returned to login | The JWT has expired or been revoked; sign in again |
| Job stays `AWAITING_DIAGNOSIS` | The `ai-reasoning` service is running; check its logs |

## Responsibility Boundaries

The frontend handles job creation, result display, live status, and admin approval decisions.

Probes belong to the **Diagnostics Engine**. Reasoning and confidence calculation belong to the **AI Reasoning Layer**. Authentication logic and API access to stored data belong to **Backend Orchestration**.

## Tooling

Vite and React with `@vitejs/plugin-react`. The React Compiler is not enabled.