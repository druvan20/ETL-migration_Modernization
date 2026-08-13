# Orchestrator Implementation Status

## Current Summary

The Global Orchestrator MVP scaffolding is implemented and verified as a high-level control plane for MMIS.

It is suitable for team-lead review as an orchestrator foundation. Agent 1, Agent 2, and Agent 3 are wired through real runtime entrypoints. Agent 4 and Agent 5 remain pending integration, so the current production-like path stops at the Agent 3 `macro_review_gateway` review.

## Current High-Level Flow

Agent 1 owns source ingestion internally. The active orchestrator happy path starts at Agent 1:

```text
agent_1
  -> agent_2
  -> human_gateway
  -> agent_3
  -> macro_review_gateway
  -> agent_4
  -> macro_review_gateway
  -> agent_5
  -> macro_review_gateway
  -> completed
```

The older `ingestion` enum value remains only as a compatibility alias that resolves to `agent_1`.
The older `macro_gate_3`, `macro_gate_4`, and `macro_gate_5` gate names remain only as compatibility aliases/docs. The active graph uses the reusable `macro_review_gateway` with phase-specific review metadata.

## MVPs Completed

| MVP | Status | Notes |
|---|---|---|
| Global state model | Done | `MMISGlobalState` stores control data, audit data, errors, HITL records, and artifact refs. |
| Orchestrator runtime config | Done | Environment-driven config, gate settings, retry settings, workspace root. |
| Typed HITL gate decision schemas | Done | `DecisionType` and `FeedbackImpact` are typed enums used in persisted gate/log records. |
| Structured orchestrator errors | Done | Includes agent execution, missing refs, invalid decisions, unauthorized artifact updates, and protected state updates. |
| Thin node wrappers | Done | Wrappers record spans/events/errors and validate returned state. Agent 1, Agent 2, and Agent 3 are wired; Agents 4-5 still need real entrypoints. |
| Artifact ownership enforcement | Done | `artifacts.py` defines which agent owns which artifact refs and blocks unauthorized updates. |
| Protected global state validation | Done | `state_validation.py` blocks accidental agent mutation of orchestrator-owned fields. |
| Routing logic | Done | Approved/rework/reject/escalate/pending and dev stop routing are implemented. |
| LangGraph flow assembly | Done | Graph metadata reflects Agent 1 through Agent 5 flow with one reusable macro review gateway after Agents 3-5. |
| Bootstrap/dev entry mode | Done | Supports full initial state and single-agent dev state. Default entry is `agent_1`. |
| Simple persistence | Done | Saves/loads `state.json`, writes `hitl_log.jsonl`, creates workspace folders. |
| FastAPI orchestration endpoints | Done | Start/status/HITL decision/resume endpoints exist. Start and resume execute the compiled async LangGraph. |
| Smoke and focused tests | Done | Smoke flow, gate routing/persistence, artifact ownership, and state validation tests exist. |
| Orchestrator layer automation check | Done | `python scripts/check_orchestrator_layer.py`. |
| Agent integration questionnaires | Done | Questionnaires exist for Agents 1-5 under `docs/`. |

## Files Implemented

```text
app/mmis_global_state.py

app/Agents/orchestrator/
  __init__.py
  artifacts.py
  bootstrap.py
  config.py
  errors.py
  gates.py
  graph.py
  nodes.py
  persistence.py
  routing.py
  state_validation.py

app/routers/
  __init__.py
  pipeline.py

scripts/
  check_orchestrator_layer.py

tests/
  test_artifact_ownership.py
  test_gate_routing_and_persistence.py
  test_orchestrator_smoke.py

docs/
  GLOBAL_ORCHESTRATOR_CONTEXT.md
  MMIS_PROJECT_CONTEXT.md
  ORCHESTRATOR_IMPLEMENTATION_STATUS.md
  about_agent1_questionnaire.md
  about_agent2_questionnaire.md
  about_agent3_questionnaire.md
  about_agent4_questionnaire.md
  about_agent5_questionnaire.md
```

## What Works Now

### Orchestrator Layer Check

Run:

```powershell
python scripts/check_orchestrator_layer.py
```

Current verified result:

```text
[PASS] compile app and tests
[PASS] required Python dependencies
[PASS] import orchestrator modules
[PASS] graph metadata
[PASS] bootstrap and workspace persistence
[PASS] HITL routing decisions
[PASS] artifact ownership enforcement
[PASS] protected global state validation

All orchestrator layer checks passed.
```

This script can also run in Docker:

```powershell
docker compose run --rm mmis-api python scripts/check_orchestrator_layer.py
```

### FastAPI

The API runs through Docker:

```powershell
docker compose up --build
```

Swagger:

```text
http://localhost:8000/docs
```

Health:

```text
GET /health
```

Pipeline endpoints:

```text
POST /pipeline/start
GET /pipeline/{run_id}/status
GET /pipeline/{run_id}/hitl/current
POST /pipeline/{run_id}/hitl/classify-feedback
POST /pipeline/{run_id}/hitl/{gate_id}/decision
POST /pipeline/{run_id}/resume
```

Current API behavior:

- Starts and persists state.
- Reads state.
- Applies HITL decisions.
- Executes the compiled async LangGraph from `/pipeline/start`.
- Resolves the next node and executes the compiled async LangGraph from `/pipeline/{run_id}/resume`.
- Agent 1, Agent 2, and Agent 3 are wired. Agent 4 and Agent 5 still need real entrypoints. Use `stop_after_agent="agent_1"` or `stop_after_agent="agent_2"` for narrower integration tests.

### Persistence

The orchestrator can create:

```text
workspace/{run_id}/
  input/
  output/
    context/
    dags/
    docs/
    logs/
    manifest/
    pyspark/
    terraform/
    tests/
  state.json
  hitl_log.jsonl
```

### HITL Routing

Supported decisions:

```text
APPROVE
REWORK
REJECT
ESCALATE
```

Feedback impact routes to the earliest affected agent:

| Feedback Impact | Route To |
|---|---|
| `SOURCE_ANALYSIS` | `agent_1` |
| `DOCUMENTATION` | `agent_2` |
| `FUTURE_STATE` | `agent_3` |
| `ARCHITECTURE` | `agent_4` |
| `IMPLEMENTATION` | `agent_5` |

`created_at` is preserved when gate decisions are applied, and `resolved_at` is set from the decision timestamp.

### Artifact Ownership

The orchestrator enforces artifact ownership after each node returns:

| Owner | Artifact refs |
|---|---|
| `agent_1` | `manifest_ref`, `analysis_report_ref` |
| `agent_2` | `technical_spec_ref`, `functional_spec_ref`, `metadata_sidecar_ref`, `tech_function_spec_ref` |
| `agent_3` | `future_state_brief_ref` |
| `agent_4` | `adrs_ref`, `architecture_diagram_ref`, `diagram_ref`, `migration_plan_ref`, `build_spec_ref` |
| `agent_5` | `final_artifacts_ref` |

Unauthorized updates are restored and recorded as structured recoverable errors.

### Protected Global State Validation

Agents are blocked from mutating orchestrator-owned fields such as:

```text
run_id
thread_id
status
mode
entry_agent
stop_after_agent
workspace_path
target_config
trace_context
human_reviewer_pool
gates
hitl_log
pipeline_run_history
errors
```

This protects the high-level control plane from accidental agent corruption.

## Agent 1 Alignment

Agent 1 owns ingestion internally. Agent 1 should write:

```text
workspace/{run_id}/output/docs/manifest/manifest.json
workspace/{run_id}/output/context/legacy_analysis_report.json
```

The orchestrator refs are:

```text
manifest_ref = workspace/{run_id}/output/docs/manifest/manifest.json
analysis_report_ref = workspace/{run_id}/output/context/legacy_analysis_report.json
```

Agent 2 and later agents should consume `analysis_report_ref`, not Agent 1 internals or raw Informatica XML.

## Important Implementation Detail

The current node wrappers are intentionally thin.

Agent 1 is wired to:

```python
from app.Agents.analyse_code_agent.agent import run_agent
```

Agent 3 is wired through `app.Agents.business_analysis_agent.agent.run`. Agents 4 and 5 still use placeholder entrypoints until their developers provide stable `run(state)` functions.

Later, each remaining wrapper should call the real agent entrypoint:

```python
from app.Agents.architecture_agent.run import run as run_agent_4


def agent_4_node(state: MMISGlobalState) -> MMISGlobalState:
    return _run_node(
        state,
        node_name="agent_4",
        status=RunStatus.PLANNING,
        agent_name="architecture_agent",
        phase="forward_engineering",
        entrypoint=run_agent_4,
    )
```

## Current Gaps / Pending Work

### 1. Remaining Real Agent Entrypoints Are Not Wired

Agent 1, Agent 2, and Agent 3 are wired and runtime-tested through the orchestrator. Agents 4 and 5 do not yet expose or are not yet connected through standard `run(state)` functions.

Required next step:

```text
Each agent team should expose:
run(state: MMISGlobalState) -> MMISGlobalState
```

### 2. API Executes LangGraph

Done. Current API endpoints bootstrap state, apply HITL decisions, persist state, resolve next nodes, and execute the compiled async LangGraph from `/pipeline/start` and `/pipeline/{run_id}/resume`.

For Agent 1-only testing, submit `/pipeline/start` with:

```json
{
  "stop_after_agent": "agent_1"
}
```

For Agent 1 plus Agent 2 testing, submit `/pipeline/start` with:

```json
{
  "stop_after_agent": "agent_2"
}
```

### 3. No LangGraph Checkpointer Yet

Current persistence is JSON based:

```text
state.json
hitl_log.jsonl
```

This is acceptable for MVP.

Future enhancement:

```text
Use LangGraph SQLite checkpointer in dev and Postgres checkpointer in production.
```

### 4. HITL Decision Endpoint Should Validate Gate State Before Production

The endpoint can apply a decision to a gate id based on saved state. Before production, it should enforce that the gate is already pending unless admin override is enabled.

Required next step:

```text
Reject HITL decisions when gate_status is not PENDING.
```

### 5. Runtime Workspace Outputs Are Not Fully Git-Ignored

Runtime folders such as:

```text
workspace/swagger_demo/
```

should not be committed.

Recommended next step:

```text
Update .gitignore to ignore runtime workspace folders while keeping workspace/ref_run_id template files.
```

### 6. Phoenix Endpoint May Need Docker Networking Review

Inside Docker, `localhost` means the container itself. If Phoenix runs on the host machine, the endpoint may need to be:

```text
http://host.docker.internal:6006/v1/traces
```

This is not blocking the orchestrator MVP, but it should be checked when validating traces in Phoenix UI.

### 7. Agent Questionnaire Files Need Developer Answers

Questionnaires exist for all 5 agents:

```text
docs/about_agent1_questionnaire.md
docs/about_agent2_questionnaire.md
docs/about_agent3_questionnaire.md
docs/about_agent4_questionnaire.md
docs/about_agent5_questionnaire.md
```

Each agent developer should fill their file so integration can confirm:

- entrypoint path
- state refs read
- artifacts consumed
- outputs produced
- refs updated
- workspace requirements
- success/failure cases
- HITL/confidence signals
- downstream contract

## Suggested Next Implementation Plan

### Next 1: Team Review

Have the team lead review:

- `app/mmis_global_state.py`
- `app/Agents/orchestrator/`
- `app/routers/pipeline.py`
- `scripts/check_orchestrator_layer.py`
- tests
- these three context/status docs

### Next 2: Collect Agent Questionnaires

Ask all agent developers to complete:

```text
docs/about_agent1_questionnaire.md
docs/about_agent2_questionnaire.md
docs/about_agent3_questionnaire.md
docs/about_agent4_questionnaire.md
docs/about_agent5_questionnaire.md
```

### Next 3: Standard Agent Entrypoint Contract

Agree with all agent developers:

```python
def run(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

Each agent should:

- read required artifact refs from state
- write outputs under `workspace/{run_id}/output/...`
- update only its own artifact refs
- avoid mutating orchestrator-owned state fields
- preserve confidence and review signals in artifact files
- return updated state

### Next 4: Wire Remaining Real Agent Entrypoints

Agent 1, Agent 2, and Agent 3 are already wired. Update `nodes.py` when Agent 4 and Agent 5 provide stable entrypoints:

```text
Agent 4 wrapper -> architecture_agent.run
Agent 5 wrapper -> etl_developer_agent.run
```

### Next 5: Continue API Graph Integration As More Agents Arrive

The following endpoints now invoke the compiled async LangGraph:

```text
POST /pipeline/start
POST /pipeline/{run_id}/resume
```

Next work is to wire Agent 4 and Agent 5 real entrypoints and validate the full happy-path execution through these endpoints.

### Next 6: Add Checkpointer

Use:

```text
SqliteSaver for dev
PostgresSaver for production
```

### Next 7: Add Runtime Workspace Gitignore

Ignore generated run folders while preserving the template:

```text
workspace/*
!workspace/ref_run_id/
!workspace/ref_run_id/**
!workspace/.gitkeep_todo.md
```

## Current Branch Notes

Known current local state may include:

```text
untracked runtime folder: workspace/swagger_demo/
untracked questionnaire docs if not yet committed
new orchestrator support files if not yet committed
```

Do not commit runtime workspace output. Commit orchestrator code/docs/tests after review.
