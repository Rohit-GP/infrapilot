# InfraPilot

> **An Agentic NOC for Explainable Network and System Diagnosis**

InfraPilot is a lightweight implementation of an **Agentic Network Operations Center (NOC)** that automates infrastructure diagnosis using structured evidence and multi-agent AI reasoning.

Instead of exposing raw diagnostic probe results, InfraPilot collects infrastructure evidence, processes it through specialized **LangGraph agents**, validates the findings, and produces **explainable root-cause hypotheses, confidence scores, and remediation recommendations**.

The system is designed as an **evidence-driven and traceable diagnostic pipeline**. AI agents reason over collected evidence rather than directly executing infrastructure diagnostics.

**Contents:** [Overview](#1-overview) · [Architecture](#2-architecture) · [Reasoning Layer](#5-langgraph-ai-reasoning-layer) · [Quick Start](#12-quick-start) · [API](#13-api) · [Future Enhancements](#17-future-enhancements)

---

## 1. Overview

Traditional infrastructure monitoring systems often provide metrics, logs, alerts, and probe results but leave the final diagnosis to an operator.

InfraPilot introduces an AI reasoning layer between infrastructure evidence and the operator.

```text
Infrastructure
     │
     ▼
Diagnostic Probes
     │
     ▼
Structured Evidence
     │
     ▼
Redis Streams
     │
     ▼
LangGraph Reasoning Layer
     │
     ├── Supervisor
     ├── Network / System / Application Analysis
     ├── Evidence Validation
     └── Final Diagnosis
     │
     ▼
Diagnostic Result
     │
     ▼
FastAPI Backend
     │
     ▼
React Dashboard
```

The architecture separates **evidence collection**, **AI reasoning**, **API orchestration**, and **presentation**, allowing each component to evolve independently.

---

## 2. Architecture

```text
                         ┌──────────────────────┐
                         │      React UI        │
                         │   Diagnostic Portal  │
                         └──────────┬───────────┘
                                    │ HTTP / WebSocket
                                    ▼
                         ┌──────────────────────┐
                         │      FastAPI         │
                         │  Backend / API Layer │
                         └──────────┬───────────┘
                                    │
                                    ▼
                         ┌──────────────────────┐
                         │ Python Diagnostics   │
                         │       Engine         │
                         └──────────┬───────────┘
                                    │ Structured Evidence
                                    ▼
                         ┌──────────────────────┐
                         │    Redis Streams     │
                         │   Event Transport    │
                         └──────────┬───────────┘
                                    │ Evidence Events
                                    ▼
                         ┌──────────────────────┐
                         │ LangGraph Reasoning  │
                         │       Layer          │
                         ├──────────────────────┤
                         │ Supervisor Agent     │
                         │ Network Agent        │
                         │ System Agent         │
                         │ Application Agent    │
                         │ Evidence Agent       │
                         │ Final Diagnosis Agent│
                         └──────────┬───────────┘
                                    │ Diagnostic Result
                                    ▼
                         ┌──────────────────────┐
                         │     PostgreSQL       │
                         │ Persistence / Audit  │
                         └──────────────────────┘
```

### Component Responsibilities

| Component              | Responsibility                                                                               |
| ---------------------- | -------------------------------------------------------------------------------------------- |
| **React**              | Provides the operator dashboard and visualization                                            |
| **FastAPI**            | Handles API requests, orchestration, authentication, job lifecycle, WebSocket updates, and the human-in-the-loop approval gate |
| **Diagnostics Engine** | Executes infrastructure probes and generates structured evidence                             |
| **Redis Streams**      | Provides asynchronous event-based communication between diagnostics and reasoning services   |
| **LangGraph**          | Orchestrates the reasoning agents                                                            |
| **PostgreSQL**         | Stores users, diagnostic results, hypotheses, recommendations, and persistent history        |
| **WebSocket**          | Pushes real-time job-status updates from the backend                                         |
| **Docker**             | Provides reproducible local development and service deployment                               |

---

## 3. Diagnostic Workflow

A typical diagnosis follows this pipeline:

```text
User
 │ Start Diagnosis
 ▼
FastAPI
 │
 ▼
Diagnostics Engine
 ├── Network Probes
 ├── Application Probes
 ├── System Probes
 └── Observability Probes
 │
 ▼
Structured Evidence
 │
 ▼
Redis Stream
 │
 ▼
Redis Consumer
 │
 ▼
LangGraph Workflow
 ├── Supervisor Agent      (identifies domains with evidence)
 ├── Network Agent
 ├── System Agent
 ├── Application Agent
 ├── Evidence Agent        (validates findings)
 └── Final Diagnosis Agent (ranks and selects root cause)
 │
 ▼
Ranked Root-Cause Hypotheses
 │
 ▼
Confidence Assessment
 │
 ▼
Recommendations
 │
 ▼
PostgreSQL
 │
 ▼
FastAPI
 │
 ▼
React Dashboard
```

The important design principle is:

> **Diagnostics collect evidence; AI agents reason over evidence.**

The AI reasoning layer does not directly perform network or system probes. This separation makes the diagnostic process more **controlled, testable, reproducible, and explainable**.

---

## 4. Evidence-Driven AI Reasoning

InfraPilot uses a standardized evidence model so that different diagnostic probes can communicate with the reasoning layer in a consistent format.

Each diagnostic observation contains:

```text
Evidence
├── job_id
├── evidence_id
├── probe_type
├── target
├── status
├── latency_ms
├── message
├── raw
├── error
├── confidence
└── timestamp
```

For example (abridged):

```text
probe_type: port
target:     api.example.com
status:     FAILED
message:    Connection to port 443 timed out
```

Severity is not stored on the evidence object. The reasoning workflow derives it from `status`.

This structured evidence is published to Redis Streams and consumed by the AI reasoning service.

---

## 5. LangGraph AI Reasoning Layer

The reasoning layer uses **LangGraph** to coordinate specialized agents.

```text
                  ┌─────────────────┐
                  │ Evidence Input  │
                  └────────┬────────┘
                           ▼
                ┌─────────────────────┐
                │   Supervisor Agent  │
                └─────────┬───────────┘
             ┌────────────┼────────────┐
             ▼            ▼            ▼
       ┌──────────┐ ┌──────────┐ ┌──────────────┐
       │ Network  │ │  System  │ │ Application  │
       │  Agent   │ │  Agent   │ │    Agent     │
       └─────┬────┘ └─────┬────┘ └──────┬───────┘
             └────────────┼─────────────┘
                          ▼
                ┌─────────────────────┐
                │   Evidence Agent    │
                │     Validation      │
                └─────────┬───────────┘
                          ▼
                ┌─────────────────────┐
                │ Final Diagnosis     │
                │ Agent               │
                └─────────────────────┘
```

### Specialized Agents

#### Supervisor Agent

Identifies which specialist domains have evidence. All three specialist agents still execute.

#### Network, System, and Application Agents

These agents are deterministic. They filter the evidence for their domain and format it into findings. They do not call an LLM.

**Network Agent**

* Ping
* DNS resolution
* TCP connectivity
* Network latency
* Connection failures

**System Agent**

* CPU utilization
* Memory utilization
* Disk utilization
* Resource saturation

**Application Agent**

* HTTP health checks
* Application availability
* Response failures
* SSL/TLS certificate issues
* Service health and log monitoring

#### Evidence Agent

Validates that each finding references a real evidence record. It rejects missing evidence IDs, removes duplicates, re-derives status and severity, and copies the evidence confidence directly from the stored probe record. This keeps unsupported findings from moving downstream.

#### Final Diagnosis Agent

Ranks the validated findings, selects the root cause, and produces hypotheses with confidence information. When configured, the optional Cloud LLM runs once at this stage.

---

## 6. Current AI Reasoning Model

The default reasoning pipeline is **deterministic and evidence-backed**:

1. Receive structured evidence.
2. Identify the active domains.
3. Format domain-specific findings.
4. Validate findings against evidence records.
5. Generate ranked diagnostic hypotheses.
6. Assign evidence-based confidence.
7. Produce an explainable final result.

Cloud LLM integration is optional. When enabled, it can replace the deterministic root cause, hypotheses, confidence values, and recommendations. When no API key is configured, the system gracefully falls back to the deterministic evidence-backed path.

### Confidence Model

The deterministic path calculates confidence at three levels:

* **Evidence confidence:** assigned per probe by the Diagnostics Engine, based on result status (`OK` = 100%, `DEGRADED` = 80%, `FAILED` = 60%, `ERROR` = 30%). Cumulative latency penalties apply above 100 ms (−5), 300 ms (−10), and 1000 ms (−15).
* **Aggregate diagnosis confidence:** computed by the Final Diagnosis Agent from the non-`OK` findings that corroborate the selected root cause:

$$
\text{aggregate confidence} = 1 - \prod_{i} (1 - c_i)
$$

* **Per-hypothesis confidence:** the finding's evidence confidence, weighted by its severity relative to all findings:

$$
\text{hypothesis confidence} = \frac{w_r}{\sum_{k} w_k} \times c_r
$$

Here $w$ is the severity weight (low = 1, medium = 2, high = 3, critical = 4) and $c_r$ is the evidence confidence of that finding.

Ping, port, service, HTTP, and SSL findings corroborate one another. DNS, CPU, memory, and disk findings corroborate only their own probe type. Healthy findings do not lower the aggregate score, but they do count toward the severity weighting of each hypothesis.

These scores are heuristics, not calibrated probabilities. LLM-provided confidence values are not calculated with these formulas. See `ai-reasoning/README.md` for the full explanation and a worked example.

---

## 7. Diagnostic Coverage

InfraPilot runs **nine default probes**.

### Network

* Ping / ICMP reachability
* DNS resolution
* TCP port connectivity

### Application

* HTTP health checks and response validation
* SSL/TLS certificate validation

### System

* CPU utilization
* Memory utilization
* Disk utilization

### Observability

* Service health and log monitoring

The diagnostic engine is designed to be modular, allowing additional probes to be added without modifying the AI reasoning architecture.

---

## 8. Features

### Diagnostic Engine

* Modular Python-based diagnostic probes
* Concurrent execution using `ThreadPoolExecutor`
* Network, application, system, and observability diagnostics
* Standardized evidence generation with per-probe confidence scoring

### Event-Driven Architecture

* Redis Streams for asynchronous evidence transport
* Decoupled diagnostics and reasoning services
* Consumer-based processing model

### AI Reasoning

* LangGraph-based multi-agent workflow
* Specialized domain agents
* Evidence validation
* Ranked diagnostic hypotheses
* Corroboration-based, evidence-backed confidence scoring
* Explainable diagnostic results

### Backend

* FastAPI REST API
* JWT authentication and role-based authorization
* Diagnostic job lifecycle management
* Diagnostic orchestration (triggers the Diagnostics Engine)
* PostgreSQL persistence
* Authenticated WebSocket job-status updates
* Human-in-the-loop approval gate that records decisions (no automated execution)

### Frontend

* React-based operator dashboard
* Diagnostic execution interface
* Live job status via WebSocket, with polling every four seconds as a fallback (currently required to detect diagnosis completion)
* Evidence visualization
* Root-cause hypothesis presentation
* Confidence and recommendation display

### Development

* Dockerized infrastructure
* Modular service architecture
* Unit and integration testing

---

## 9. Technology Stack

| Layer                   | Technology                   |
| ----------------------- | ---------------------------- |
| Frontend                | React (Vite)                 |
| Backend / API           | FastAPI                      |
| Diagnostics Engine      | Python, `ThreadPoolExecutor` |
| AI Reasoning            | LangGraph                    |
| Messaging               | Redis Streams                |
| Database                | PostgreSQL                   |
| Real-Time Communication | WebSocket                    |
| Containerization        | Docker                       |
| API Documentation       | OpenAPI / Swagger            |

---

## 10. Repository Structure

```text
InfraPilot/
│
├── ai-reasoning/
│   ├── src/
│   │   ├── graph/
│   │   │   ├── workflow.py
│   │   │   ├── state.py
│   │   │   └── nodes/
│   │   │       ├── network_agent.py
│   │   │       ├── system_agent.py
│   │   │       ├── application_agent.py
│   │   │       ├── evidence_agent.py
│   │   │       ├── supervisor_agent.py
│   │   │       └── final_diagnosis_agent.py
│   │   ├── core/
│   │   │   └── config.py
│   │   ├── llm/
│   │   │   └── client.py
│   │   ├── persistence/
│   │   │   ├── db.py
│   │   │   └── repository.py
│   │   ├── consumers/
│   │   │   └── redis_consumer.py
│   │   └── main.py
│   ├── tests/
│   ├── consumer_demo.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── README.md
│
├── backend-orchestration/
│   ├── src/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── websocket/
│   │   ├── __init__.py
│   │   └── main.py
│   ├── tests/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── README.md
│
├── diagnostics-engine/
│   ├── src/
│   │   ├── probes/
│   │   │   ├── network/
│   │   │   ├── application/
│   │   │   ├── system/
│   │   │   └── observability/
│   │   └── core/
│   ├── tests/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── README.md
│
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   └── App.jsx
│   └── ...
│
├── docs/
│   ├── er.png
│   ├── class diagram.png
│   ├── backend.md
│   ├── workflow.pdf
│   ├── architecture.pdf
│   └── activity diagram.pdf
│
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## 11. Development Status

| Component                      | Status                         |
| ------------------------------ | ------------------------------ |
| Repository structure           | ✅ Completed                   |
| Diagnostics Engine             | ✅ Implemented                 |
| Structured Evidence Model      | ✅ Implemented                 |
| Redis Streams Integration      | ✅ Implemented                 |
| LangGraph Multi-Agent Workflow | ✅ Implemented                 |
| Evidence Validation            | ✅ Implemented                 |
| Corroboration-Based Confidence | ✅ Implemented                 |
| FastAPI Backend                | ✅ Implemented                 |
| PostgreSQL Persistence         | ✅ Implemented                 |
| WebSocket Real-Time Updates    | ✅ Implemented                 |
| Human-in-the-Loop Approval     | ✅ Implemented (decision gate) |
| React Dashboard                | ✅ Implemented                 |
| Cloud LLM Integration          | ✅ Implemented                 |

See each component's README for its own detailed implementation checklist.

---

## 12. Quick Start

### Prerequisites

Make sure the following are installed:

* Python 3.10+
* Node.js
* Docker
* Docker Compose
* PostgreSQL
* Redis

---

### 12.1 Start Redis and Postgres

```bash
docker compose up -d redis postgres
```

---

### 12.2 Setup the Diagnostics Engine

```bash
cd diagnostics-engine

python3 -m venv venv
```

### Linux / macOS

```bash
source venv/bin/activate
```

### Windows

```bash
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

---

### 12.3 Start the Backend Orchestration API

```bash
cd ../backend-orchestration
pip install -r requirements.txt

export DATABASE_URL=postgresql+psycopg2://USERNAME:PASSWORD@localhost:5432/infrapilot
export JWT_SECRET_KEY=your_local_secret_here
export DIAGNOSTICS_ENGINE_DIR=../diagnostics-engine
export DIAGNOSTICS_ENGINE_PYTHON=python3

uvicorn src.main:app --reload
```

API docs: `http://localhost:8000/docs`

---

### 12.4 Start the AI Reasoning Service

```bash
cd ../ai-reasoning

pip install -r requirements.txt

python -m src.main
```

The service reads structured diagnostic evidence from Redis Streams, runs the LangGraph workflow, and persists the diagnosis.

To enable the optional Cloud LLM, set `GROQ_API_KEY` in the environment first.

> `consumer_demo.py` only tails and prints Redis evidence. It does not run a diagnosis.

---

### 12.5 Start the Frontend

```bash
cd ../frontend
npm install
npm run dev
```

---

### 12.6 Run Tests

From the repository root:

```bash
cd diagnostics-engine
pytest tests/ -v

cd ../ai-reasoning
pytest tests/ -v

cd backend-orchestration
pytest tests -v
```

---

### 12.7 Or, run the backend services with Docker Compose

```bash
docker compose up --build
```

This starts Redis, PostgreSQL, the backend, and the AI reasoning service together. The Diagnostics Engine has no standalone container; the backend runs it as a subprocess.

* The React frontend is **not** included. Start it separately (see 12.5).
* `GROQ_API_KEY` is not currently passed to the AI container. Add it to that service's environment in `docker-compose.yml` to enable the LLM.

---

## 13. API

The backend exposes REST APIs for authentication, target management, diagnosis job execution, diagnostic result retrieval, and remediation approvals.

Interactive API documentation is available through FastAPI:

```text
http://localhost:8000/docs
```

and:

```text
http://localhost:8000/redoc
```

The API layer is responsible for communicating with the diagnostic and reasoning services while keeping the frontend independent from internal service implementations. See `backend-orchestration/README.md` for router details, the job lifecycle, and a note on how to authenticate through Swagger.

---

## 14. Database

PostgreSQL is used for persistent application and diagnostic data.

The database is responsible for maintaining information such as:

* Users
* Targets
* Diagnostic jobs
* Evidence
* Diagnostic hypotheses (and the hypothesis–evidence links that support them)
* Job recommendations
* Approval decisions
* Historical diagnostic information

Redis Streams is used for **event transport**, while PostgreSQL is the primary store for **diagnosis state, application data, and audit history**. Docker Compose enables an append-only volume for Redis, so stream messages can persist, but Redis is not the final source of diagnosis state.

This separation prevents the messaging layer from becoming the primary persistence mechanism.

---

## 15. Explainability

A core objective of InfraPilot is to avoid producing unexplained AI conclusions.

A diagnostic result should establish a relationship between:

```text
Evidence → Observation → Agent Finding → Hypothesis → Confidence → Recommendation
```

For example, on the deterministic path:

```text
Evidence:
TCP connection to port 443 failed
DNS resolution succeeded
Host responded to ICMP

        ↓

Hypothesis:
TCP port check on 443 failed (HTTPS service may be unreachable)

        ↓

Confidence (before any latency penalty):
Aggregate diagnosis: 60%   (one failed probe)
Hypothesis:          36%

  (port weight / (port + DNS + ping weights)) × port confidence
= (3 / (3 + 1 + 1)) × 0.60
= 0.36

        ↓

Recommendation:
Verify HTTPS service availability and
inspect the service listening on port 443.
```

This allows an operator to understand **why** a diagnosis was produced rather than receiving only a final label.

---

## 16. AI Capabilities

### Available Today

* Optional Cloud LLM enhancement for natural-language synthesis and explanation
* Multiple ranked diagnostic hypotheses
* Evidence-linked explanations and remediation recommendations

### Planned

* Advanced root-cause analysis
* Improved confidence calibration
* Explainable evidence graphs
* Operator learning mode
* Interactive diagnostic assistance
* Context-aware remediation recommendations
* Automated remediation with explicit operator authorization (building on the existing approval gate)

---

## 17. Future Enhancements

### Diagnostic Expansion

* Additional network protocols
* Container diagnostics
* Database health checks
* Cloud infrastructure diagnostics
* Kubernetes diagnostics
* Distributed service diagnostics

### AI Reasoning

* Additional specialized agents
* Evidence graph generation
* Historical incident correlation
* Retrieval-augmented diagnosis
* Deeper LLM-assisted reasoning
* Continuous evaluation of diagnostic accuracy
* Semantic (non-probe-name) root-cause grouping

### Platform

* Migration of the Diagnostics Engine from `ThreadPoolExecutor` to `asyncio`, a better design mainly for a larger, fully asynchronous production system
* Real-time infrastructure topology visualization
* Persistent incident history
* Audit trails
* Finer-grained operator roles
* Scalable distributed workers
* Advanced WebSocket event streaming, including diagnosis-completion notifications
* Alembic-based schema migrations (replacing `create_all()`)

### Evaluation

The system can be evaluated using:

* Diagnostic accuracy
* Root-cause identification accuracy
* Confidence calibration
* End-to-end latency
* Evidence processing throughput
* Agent execution latency
* System scalability

---

## 18. Project Scope

InfraPilot is **not intended to replace enterprise Network Operations Centers (NOCs)**.

It is a lightweight, reproducible prototype for studying:

* Automated infrastructure diagnostics
* Structured evidence collection
* Event-driven diagnostic architectures
* Multi-agent AI reasoning
* Explainable root-cause analysis
* Evidence-backed confidence assessment
* AI-assisted operator workflows
* Human-in-the-loop decision making

The primary objective is to demonstrate how **structured infrastructure evidence can be transformed into explainable diagnostic intelligence through an agentic reasoning architecture**.

---

## 19. Design Principles

InfraPilot follows several core principles:

### Evidence First

AI reasoning should be grounded in collected infrastructure evidence.

### Separation of Concerns

Diagnostics, messaging, reasoning, persistence, and presentation are independent components.

### Explainability

Every diagnostic hypothesis should be traceable to supporting evidence.

### Modularity

New probes and reasoning agents should be addable without redesigning the entire system.

### Human Oversight

Potentially sensitive remediation actions should require explicit operator approval.

### Reproducibility

The diagnostic pipeline should produce deterministic and testable results wherever possible.

---

## 20. Documentation

Detailed implementation information is available in the individual module documentation:

```text
docs/
├── er.png
├── class diagram.png
├── backend.md
├── workflow.pdf
├── architecture.pdf
└── activity diagram.pdf
```

Module-specific documentation is also available in:

```text
ai-reasoning/README.md
backend-orchestration/README.md
diagnostics-engine/README.md
frontend/README.md
```

---

## License

This project is developed as an academic and research-oriented prototype for studying AI-assisted infrastructure diagnosis.
