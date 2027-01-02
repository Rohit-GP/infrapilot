# AI Reasoning Layer (LangGraph)

The **AI Reasoning Layer** is the diagnostic reasoning component of **InfraPilot**. It consumes infrastructure evidence from Redis Streams, processes it through specialized LangGraph agents, validates their findings, and writes an explainable, evidence-backed diagnosis to PostgreSQL.

A deterministic diagnosis is always computed. An optional cloud LLM (Groq) can then synthesize and explain it.

## Architecture

```text
Backend Orchestration (FastAPI)
              │ triggers
              ▼
      Diagnostics Engine
              │ publishes evidence
              ▼
        Redis Streams
              │
              ▼
       Redis Consumer          collects evidence by job
              │
              ▼
        Supervisor Agent       records which domains have evidence
              │
       ┌──────┼──────┐         fan-out: all three always run
       ▼      ▼      ▼
    Network System Application
       │      │      │
       └──────┼──────┘
              ▼
       Evidence Agent          validates findings
              │
              ▼
    Final Diagnosis Agent      deterministic diagnosis,
              │                then optional Groq call
              ▼
          PostgreSQL
```

## Running the Service

With Docker Compose, from the repository root:

```bash
docker compose up -d ai-reasoning
```

To run it standalone on the host instead, start Redis and PostgreSQL, and stop the Compose consumer so the two don't compete for messages:

```bash
docker compose up -d redis postgres
docker compose stop ai-reasoning

cd ai-reasoning
pip install -r requirements.txt
python -m src.main
```

A host-run service needs `localhost` in `DATABASE_URL` and `REDIS_HOST`.

Publish evidence from another terminal, starting at the repository root:

```bash
cd diagnostics-engine
python -m src.main --target example.com --publish
```

A standalone publish like this has no matching `DiagnosisJob`, so the result is not saved to PostgreSQL. Use the dashboard or backend API for a persisted diagnosis.

`consumer_demo.py` is a debug-only stream tailer. It does not run the reasoning workflow.

## Evidence Collection

The consumer reads the stream through a consumer group (`XREADGROUP`), acknowledges messages (`XACK`), and groups events by `job_id`. A job is processed when either:

* all nine known probe types have been observed, or
* no new evidence has arrived for the idle timeout (15 seconds by default).

The known types are `ping`, `dns`, `port`, `service`, `http`, `ssl`, `cpu`, `memory`, and `disk`. The idle timeout matters because a job may intentionally run only a subset of probes.

```text
[redis] evidence received job=<job-id> probe=cpu status=ok
[redis] evidence received job=<job-id> probe=dns status=ok
```

Evidence accumulators are held in memory. Restarting the consumer may lose incomplete state, and `XACK` does not restore it.

## Agents

### Supervisor Agent

Identifies the probe types present, determines `required_agents`, and passes that list into the LLM payload. It does not route conditionally and does not choose the root cause. All three specialists run.

### Specialist Agents

| Agent | Evidence |
| --- | --- |
| Network (`network_agent.py`) | Ping, DNS, TCP port |
| System (`system_agent.py`) | CPU, memory, disk |
| Application (`application_agent.py`) | HTTP, SSL/TLS, service/log |

### Evidence Agent

Performs validation and provenance checks:

* verifies that each evidence ID exists for the job
* removes duplicate evidence IDs
* re-derives status and severity from the source evidence
* copies the source evidence confidence
* removes unsupported findings

It does not perform causal correlation or build an evidence graph.

### Final Diagnosis Agent

Always calculates a deterministic diagnosis first: it ranks problematic findings, selects the strongest root-cause candidate, calculates confidence, and generates recommendations. If `GROQ_API_KEY` is configured, it then calls Groq.

* API, network, and validation failures fall back to the deterministic output.
* An accepted LLM result **replaces** the deterministic root cause, confidence, recommendations, and hypotheses.

Recommendations are never executed automatically.

## Confidence

There are three distinct values.

| Value | Scale | Meaning |
| --- | --- | --- |
| Evidence confidence | 0–100 | Reliability of one probe result |
| Aggregate confidence | 0–1 | Support for the selected root cause |
| Hypothesis confidence | 0–1 | Weighting of one ranked finding |

The formulas below describe the deterministic path. An accepted LLM result supplies its own values.

### Evidence Confidence

The Diagnostics Engine assigns a base value from the result status:

| Status | Base value |
| --- | ---: |
| OK | 100 |
| DEGRADED | 80 |
| FAILED | 60 |
| ERROR | 30 |

Latency penalties are cumulative:

| Latency | Penalty |
| --- | ---: |
| Over 100 ms | 5 |
| Over 300 ms | 10 more |
| Over 1000 ms | 15 more |

For example, an OK result at 350 ms scores `100 - 5 - 10 = 85`.

### Aggregate Confidence

$$
\text{aggregate confidence} = 1 - \prod_{i} (1 - c_i)
$$

`c_i` is the evidence confidence, divided by 100, of each corroborating finding. Healthy and low-severity findings are excluded, so they don't lower the score.

* `ping`, `port`, `service`, `http`, and `ssl` can corroborate one another.
* `dns`, `cpu`, `memory`, and `disk` each corroborate only their own probe type.

Example with five corroborating findings:

```text
ping = 0.60;  port, service, http, ssl = 0.30 each

1 - (0.40 × 0.70 × 0.70 × 0.70 × 0.70) ≈ 0.90
```

### Hypothesis Confidence

```text
hypothesis_confidence =
    (finding severity weight / sum of all finding severity weights)
    × (finding evidence confidence / 100)
```

Healthy and low-severity findings are included in the severity weighting here. A hypothesis score therefore need not equal the aggregate score.

### Example Output

A memory-only corroborating finding with evidence confidence 80 and no latency penalty (recommendation text is illustrative):

```json
{
  "root_cause": "Memory utilization is elevated at 81.5%.",
  "confidence": 0.80,
  "recommendations": ["Investigate memory usage."]
}
```

## Cloud LLM Enhancement

### Input

| Sent to the LLM | Not sent |
| --- | --- |
| Job ID, target, required agents | Raw evidence and raw metrics |
| Per finding: agent, probe, severity, finding text | Evidence IDs, evidence confidence, latency |

The target and finding text leave your environment when this feature is enabled.

```json
{
  "job_id": "<job-id>",
  "target": "example.com",
  "required_agents": ["application", "network", "system"],
  "findings": [
    {
      "agent": "system",
      "probe": "memory",
      "severity": "medium",
      "finding": "Memory utilization is elevated at 81.5%."
    }
  ]
}
```

### Validation

* Confidence values come from the model, not the noisy-OR formula. Values outside `[0,1]` are clamped.
* Invalid supporting probe names are dropped.
* If no parsed hypothesis has a valid probe, the response is rejected and the deterministic diagnosis is used.

The LLM provides optional synthesis across findings, with grounding enforced by probe-name validation. Cross-domain reasoning and semantic root-cause grouping are not algorithmically guaranteed, and confidence is not calibrated.

## Persistence

This layer persists diagnosis results through `src/persistence/repository.py`. The backend owns job creation and the REST lifecycle, and both services write to PostgreSQL.

For an existing `DiagnosisJob`, the repository:

* sets the status to `COMPLETED`
* stores the aggregate confidence and root cause
* inserts recommendations and hypotheses as separate records
* inserts hypothesis–evidence links (`SUPPORTS` relation)
* commits, or rolls back on failure

If no matching job exists, persistence is skipped. Persistence failures do not stop the consumer loop, so check the logs if a job stays in `AWAITING_DIAGNOSIS`.

Database constraints:

* aggregate and hypothesis confidence are within `[0,1]`
* evidence confidence is within `[0,100]`
* hypothesis rank is unique per job

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `REDIS_HOST` | `localhost` | Redis host |
| `REDIS_PORT` | `6379` | Redis port |
| `REDIS_STREAM` | `diagnostics:evidence` | Evidence stream |
| `REDIS_CONSUMER_GROUP` | `reasoning-agents` | Consumer group |
| `REDIS_CONSUMER_NAME` | `reasoning-agent-1` | Consumer name |
| `REASONING_JOB_IDLE_TIMEOUT_S` | `15` | Idle time before a job is processed |
| `REASONING_POLL_INTERVAL_S` | `1` | Redis polling interval |
| `DATABASE_URL` | local PostgreSQL URL | SQLAlchemy connection |
| `GROQ_API_KEY` | none | Optional LLM key |
| `LLM_MODEL` | `llama-3.3-70b-versatile` | Groq model |
| `LLM_MAX_TOKENS` | `1024` | Maximum response tokens |
| `LLM_TIMEOUT_S` | `30` | LLM timeout in seconds |

Keep credentials in the root `.env`, which Git ignores, and never commit them. The current Compose file does not pass `GROQ_API_KEY` to this service. See `DEPLOYMENT.md` for the override that enables it.

## Tests

```bash
cd ai-reasoning
pytest tests -v
```

## Project Structure

```text
ai-reasoning/
├── src/
│   ├── consumers/
│   │   └── redis_consumer.py
│   ├── core/
│   │   ├── __init__.py
│   │   └── config.py
│   ├── graph/
│   │   ├── workflow.py
│   │   ├── state.py
│   │   └── nodes/
│   │       ├── _specialist.py
│   │       ├── supervisor_agent.py
│   │       ├── network_agent.py
│   │       ├── system_agent.py
│   │       ├── application_agent.py
│   │       ├── evidence_agent.py
│   │       └── final_diagnosis_agent.py
│   ├── llm/
│   │   └── client.py
│   ├── persistence/
│   │   ├── __init__.py
│   │   ├── db.py
│   │   └── repository.py
│   └── main.py
├── tests/
├── consumer_demo.py
├── requirements.txt
├── Dockerfile
└── README.md
```

## Status and Future Work

Redis consumption, the LangGraph workflow, deterministic diagnosis, the optional LLM path, and result persistence are implemented.

Future work includes confidence calibration, quantitative benchmarks against known faults, database migrations, and consumer durability.

User authentication, job lifecycle management, the REST API, WebSocket updates, remediation approval, and the dashboard belong to the Backend Orchestration and Frontend components.