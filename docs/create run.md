# Create And Run Pipeline

## Current Scope

Current branch:

```text
integration/agent4-orchestrator
```

Current runnable orchestrator flow:

```text
agent_1
-> agent_2
-> human_gateway
-> agent_3
-> macro_review_gateway(FUTURE_STATE)
-> agent_4
-> agent_4_review
-> macro_review_gateway(ARCHITECTURE)
```

Agent 5 is still pending, so manual Agent 1-4 tests should normally stop at `macro_review_gateway` with `review_phase=ARCHITECTURE`.

## Quick Start

```powershell
cd C:\Users\drgn\Product\ETL_Migration_Intelligence_System
docker compose up -d --build
docker compose ps
```

Open:

```text
Swagger: http://localhost:8000/docs
Phoenix: http://localhost:6006
```

## Full Manual Flow

Use:

```text
docs/MANUAL_E2E_TEST_AGENT1_TO_AGENT4.md
```

That guide includes:

```text
POST /pipeline/start
GET  /pipeline/{run_id}/status
GET  /pipeline/{run_id}/hitl/current
POST /pipeline/{run_id}/hitl/classify-feedback
POST /pipeline/{run_id}/hitl/{gate_id}/decision
POST /pipeline/{run_id}/resume
```

It also includes approval and rework examples for:

```text
human_gateway
macro_review_gateway(FUTURE_STATE)
agent_4_review
macro_review_gateway(ARCHITECTURE)
```

## Automated Endpoint Smoke Test

Run from Git Bash, WSL, or any shell with `bash`, `curl`, and `jq`:

```bash
BASE_URL=http://localhost:8000 RUN_ID=etl-repo-005-agent4-e2e scripts/e2e_agent1_to_agent4.sh
```

Optional one-time Agent 4 rework pass:

```bash
AGENT4_REWORK_ONCE=1 BASE_URL=http://localhost:8000 RUN_ID=etl-repo-005-agent4-rework scripts/e2e_agent1_to_agent4.sh
```

By default, the script stops at the architecture macro review because Agent 5 is pending.

## Validation

```powershell
docker compose run --rm mmis-api python scripts/check_orchestrator_layer.py
docker compose run --rm mmis-api python -m pytest -q
```

Expected latest full-suite shape:

```text
89 passed, 5 skipped
```

The skipped tests depend on local Agent 4 sample files under `workspace/`. Runtime `workspace/` files must not be committed.

## COBOL Versioned HITL Flow

For the broad COBOL regression that keeps rework inside one pipeline run and verifies latest artifact versions are used downstream, run:

```bash
BASE_URL=http://localhost:8000 RUN_ID=COBOL-repo-005-versioned-hitl scripts/e2e_cobol_hitl_matrix.sh
```

This script uses one `run_id` and verifies:

```text
Agent 2 rework -> creates v2 docs -> state refs point to v2
Agent 3 consumes Agent 2 v2 -> creates v1 future-state brief
Agent 3 rework -> creates v2 future-state brief -> state ref points to v2
Agent 4 consumes latest Agent 2/3 refs
Agent 4 draft rework -> rebuilds draft through SQLite checkpoint
Agent 4 approval -> creates final architecture refs
Architecture macro rework -> routes back to Agent 4, but does not resume into Agent 5
```

Terminal `REJECT` and `ESCALATE` checks are intentionally not part of the continuing version flow because they stop a run. If those are needed, run them separately with dedicated throwaway run ids.

The script writes response JSON, Docker logs, and Docker memory stats under `/tmp/mmis-cobol-versioned-hitl-*`.