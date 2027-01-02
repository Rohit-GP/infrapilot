# Diagnostics Engine — Python Probing Engine

The **Diagnostics Engine** is the evidence-collection component of **InfraPilot**. It runs diagnostic probes and produces `Evidence` results for the backend orchestration and AI reasoning layers.

It runs on its own without PostgreSQL, FastAPI, or LangGraph. Redis publishing is optional and is used in the complete diagnostic pipeline.

## Probes

```text
Diagnostics Engine
│
├── Network:      dns, ping, port
├── Application:  http, ssl
├── Observability:  service
└── System:       cpu, memory, disk
```

### What each probe measures

| Probes | Measured from |
| --- | --- |
| `dns`, `ping`, `port`, `http`, `ssl` | The target, as seen from the engine's host |
| `cpu`, `memory`, `disk` | **The host running the engine, not the target** |
| `service` | An HTTP health URL and, optionally, a local log file |

In the Compose deployment the engine runs inside the backend container, so CPU, memory, and disk reflect that container's environment. Measuring a remote machine's resources needs an exporter or agent, SSH access, or another external integration.

## Role in the InfraPilot Architecture

```text
Frontend → Backend Orchestration (FastAPI) → Diagnostics Engine
                                                   │
                                                   ▼
                                                Evidence
                                                   │
                                   Redis Streams → AI Reasoning (LangGraph)
```

The backend invokes the engine as a subprocess.

## Evidence Output

The engine's `Evidence` object (`src/core/models.py`) has these fields:

`evidence_id`, `probe_type`, `target`, `status`, `latency_ms`, `message`, `raw`, `error`, `confidence`, `job_id`, `timestamp`

Names such as `observed_result`, `result_status`, and `evidence_confidence` belong to the backend's persisted form, not to the raw engine output.

### Evidence Confidence

`src/core/confidence.py` assigns a score from 0 to 100 based on `status`:

| Status | Base score |
| --- | ---: |
| OK | 100 |
| DEGRADED | 80 |
| FAILED | 60 |
| ERROR | 30 |

Latency deductions are cumulative, and the score never goes below zero:

| Latency | Deduction |
| --- | ---: |
| Over 100 ms | 5 |
| Over 300 ms | 10 more |
| Over 1000 ms | 15 more |

For example, an OK result at 350 ms scores `100 - 5 - 10 = 85`.

## Status Rules

| Probe | OK | DEGRADED | FAILED |
| --- | --- | --- | --- |
| CPU | Below warning | At or above warning | At or above critical |
| Memory | Below warning | At or above warning | At or above critical |
| Disk | Worst mount below warning | Worst mount at or above warning | Worst mount at or above critical |
| HTTP | Expected response, acceptable latency | Warning latency | Wrong status or body, or critical latency |
| SSL | More than 30 days remaining | More than 7, up to 30 days | 7 days or fewer, or expired |
| Port | Every configured port open | Some ports open | No ports open |
| Ping | No packet loss | Partial packet loss | 100% loss or non-zero ping result |
| Service | Health and log checks pass | Log issues | Health endpoint failure |
| DNS | Name resolves | Not used | Resolution failure |

Unexpected exceptions produce `ERROR`.

### Probe behavior

* **DNS** uses the system resolver, or `dnspython` when `--dns-server` is set, and reports latency. DNS lookup latency is not end-to-end application latency.
* **Port** uses `connect_ex()`, so ordinary refused connections don't rely on raised exceptions. Latency is the average across all configured ports.
* **Ping** runs the system `ping` binary, which avoids the elevated privileges raw ICMP sockets usually need.
* **Service/log** checks the health URL and optionally scans the last 200 log lines for patterns such as `ERROR`, `FATAL`, `Exception`, `Traceback`, `panic`, `OOM`, and `refused`. A health failure takes priority over log issues. A missing log file is reported as a degraded log issue.

### Unconfigured probes

* The HTTP probe is skipped unless `--http-url` is given. It returns `DEGRADED` with confidence 80 and a message saying it was skipped.
* The service probe returns `DEGRADED` when neither a health URL nor a log path is configured. The CLI always sets a health URL (`https://<target>` by default), so from the CLI the probe runs an HTTPS check even without `--service-url`.

A `DEGRADED` result from a skipped probe is not a confirmed fault, but downstream diagnosis still treats it as a medium-severity finding.

## Concurrency

The runner executes the selected probes with a `ThreadPoolExecutor`, using one worker per probe, and collects results with `as_completed()`. It does not use `asyncio`. Threads suit this work, which mostly waits on sockets, HTTP requests, subprocesses, and system calls.

The CLI sorts results by `probe_type.value` before printing and publishing, so output order is consistent.

Each probe handles its own exceptions and returns an `Evidence` result, so the runner needs no probe-specific error handling.

## Setup

```bash
cd diagnostics-engine
python3 -m venv venv

# Linux/macOS
source venv/bin/activate

# Windows PowerShell
# .\venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

## Usage

```bash
# Default run
python -m src.main --target example.com

# Custom ports
python -m src.main --target example.com --ports 22,80,443,8080

# Selected probes
python -m src.main --target example.com --probes dns,port

# Specific DNS server
python -m src.main --target example.com --dns-server 8.8.8.8

# HTTP check
python -m src.main --target example.com --http-url https://example.com

# Health check and log scan
python -m src.main --target localhost --service-url http://localhost:8080/health --log-path "C:\logs\myapp\app.log"

# Publish to Redis
python -m src.main --target example.com --publish
```

### Options

| Option | Default | Purpose |
| --- | --- | --- |
| `--target` | none | Target to diagnose |
| `--ports` | `80,443` | Ports to check |
| `--probes` | default set | Comma-separated probe names |
| `--dns-server` | system resolver | Custom DNS server |
| `--http-url` | none (HTTP skipped) | HTTP health check URL |
| `--service-url` | `https://<target>` | Service health URL |
| `--log-path` | none | Log file to scan |
| `--publish` | off | Publish evidence to Redis |
| `--job-id` | none | Job ID already created by the backend |

### Default thresholds and timeouts

| Setting | Warning | Critical |
| --- | ---: | ---: |
| CPU | 75% | 90% |
| Memory | 80% | 95% |
| Disk | 80% | 90% |
| HTTP latency | 1000 ms | 3000 ms |
| SSL days remaining | 30 | 7 |

Ping sends 4 packets with a 2-second timeout. Timeouts are 3 seconds for port and DNS checks, and 5 seconds for HTTP and SSL checks.

### Exit Codes

* `0`: no probe returned `FAILED` or `ERROR`. `DEGRADED` results, including a skipped HTTP probe, still exit `0`.
* `1`: at least one probe returned `FAILED` or `ERROR`. This includes the default service check failing on a target that doesn't serve HTTPS.

## Redis Publishing

With `--publish`, the publisher creates the stream and consumer group if needed and adds evidence with `XADD`. If Redis is unavailable, it warns and continues, and the probe results are still printed as JSON. The backend can still store that evidence, but the AI reasoning service will not receive it, so the job will not be diagnosed.

## Running Tests

```bash
# All tests
pytest tests -v

# One area
pytest tests/test_network_probes.py -v
pytest tests/test_application_probes.py -v
pytest tests/test_system_probes.py -v
pytest tests/test_observability_probes.py -v
```

Port and DNS tests use loopback. Application and system tests use mocks, and the observability tests cover the service/log probe. Ping and some network behavior may need mocks or external availability, and system `ping` behavior can vary across CI environments.

## Docker

The backend and diagnostics images install `iputils-ping` so the ping command is available.

## Extending the Probe System

Add new probes, such as a database probe, under `src/probes/` and register them in `PROBE_REGISTRY` in `src/core/runner.py`.

## Integration Boundaries

The engine collects evidence. It does not determine root cause, rank hypotheses, make remediation decisions, manage the job lifecycle, or access PostgreSQL. Those belong to **Backend Orchestration** and **AI Reasoning**.