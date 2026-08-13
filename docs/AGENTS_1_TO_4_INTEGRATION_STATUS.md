# Agent Integration Status: Agent 1 To Agent 4

## Current Branch

```text
integration/agent4-orchestrator
```

Current working integration line:

```text
high-level orchestrator -> Agent 1 -> Agent 2 -> HITL -> Agent 3 -> macro review -> Agent 4
```

Agent 5 is still pending.

## Planned Architecture

```mermaid
flowchart LR
    user[User / Frontend]
    api[FastAPI Pipeline API]
    orch[High-Level Orchestrator<br/>LangGraph State Machine]
    oq[Open Questions]
    review[Human Review Gates]
    rework[Rework Loop]
    storage[(Local Artifact Storage<br/>workspace/run_id/output)]
    checkpoints[(SQLite Checkpoints<br/>Agent 4)]
    phoenix[Phoenix Traces / Logs]
    final[Final Output]

    a1[Agent 1<br/>analyse_code_agent]
    a2[Agent 2<br/>document_code_agent]
    a3[Agent 3<br/>business_analysis_agent]
    a4[Agent 4<br/>architecture_agent]
    a5[Agent 5<br/>etl_developer_agent<br/>pending]

    user <--> api
    api <--> orch
    orch --> a1 --> a2 --> review
    review -->|approve| a3 --> oq --> review
    review -->|future-state approve| a4
    a4 --> checkpoints
    a4 --> review
    review -->|architecture approve| a5
    a5 --> final

    orch --> storage
    orch --> phoenix
    review -->|rework| rework --> a1
    rework --> a2
    rework --> a3
    rework --> a4
```

## What Is Done

### Agent 1: Source Analysis

Status: integrated and Docker-tested.

Agent 1 runs from the orchestrator flow through `agent_1_node`. The orchestrator supports the async Agent 1 entrypoint and preserves orchestrator-owned state fields.

Expected outputs:

```text
workspace/{run_id}/output/docs/manifest/manifest.json
workspace/{run_id}/output/context/legacy_analysis_report.json
```

State refs populated:

```text
manifest_ref
analysis_report_ref
```

### Agent 2: Documentation

Status: integrated and Docker-tested.

Agent 2 runs after Agent 1 and creates technical specification, functional specification, and metadata sidecar artifacts. The flow pauses at `human_gateway` for human approval before Agent 3.

State refs populated:

```text
technical_spec_ref
functional_spec_ref
metadata_sidecar_ref
```

### Human Gateway After Agent 2

Status: integrated.

Frontend/API flow:

```text
GET  /pipeline/{run_id}/hitl/current
POST /pipeline/{run_id}/hitl/human_gateway/decision
POST /pipeline/{run_id}/resume
```

Typical routing:

```text
APPROVE -> agent_3
REWORK + SOURCE_ANALYSIS -> agent_1
REWORK + DOCUMENTATION -> agent_2
REJECT / ESCALATE -> stop or wait for external action
```

### Agent 3: Business Analysis / Future State

Status: integrated and Docker-tested.

Agent 3 consumes Agent 1 and Agent 2 refs and produces the future-state brief. After Agent 3, the orchestrator opens `macro_review_gateway` with `review_phase=FUTURE_STATE`.

State ref populated:

```text
future_state_brief_ref
```

Open questions are exposed through:

```text
GET /pipeline/{run_id}/hitl/current
```

Answers are submitted with the normal HITL decision request. There is no separate open-question answer endpoint.

### Macro Review Gateway

Status: integrated.

The old separate macro gates were consolidated into:

```text
macro_review_gateway
```

The active review phase determines routing:

```text
FUTURE_STATE -> Agent 3 review
ARCHITECTURE -> Agent 4 review
IMPLEMENTATION -> Agent 5 review
```

### Agent 4: Architecture

Status: integrated at adapter/orchestrator level and Docker-tested with focused tests.

Agent 4 consumes upstream JSON refs and produces the architecture package. Agent 4 also has an internal draft review point. The orchestrator no longer auto-approves that internal HITL.

Current Agent 4 flow:

```text
agent_4 draft generation
-> agent_4_review gate
-> user approves or requests Agent 4 rework
-> Agent 4 resumes from SQLite checkpoint
-> final architecture artifacts are persisted
-> macro_review_gateway(review_phase=ARCHITECTURE)
```

State refs populated after Agent 4 finalization:

```text
adrs_ref
architecture_diagram_ref
diagram_ref
migration_plan_ref
build_spec_ref
```

### Agent 4 Internal HITL

Status: integrated.

Gate id:

```text
agent_4_review
```

Purpose:

```text
Review Agent 4 draft migration plan and review manifest before final architecture/build-spec artifacts are persisted.
```

Typical routing:

```text
APPROVE -> resume Agent 4 from checkpoint and produce final architecture artifacts
REWORK + ARCHITECTURE -> resume Agent 4 with rejected payload and regenerate draft
REWORK + SOURCE_ANALYSIS -> agent_1
REWORK + DOCUMENTATION -> agent_2
REWORK + FUTURE_STATE -> agent_3
```

## Pending

1. Agent 5 integration is not done yet.
2. Full real-repository manual Agent 1-4 API run should be repeated after every Agent 4 adapter change.
3. Agent 4 internal checkpoint resume should be verified with both approve and rework paths using real artifacts.
4. Browser artifact preview/download endpoints are still not available. Current APIs return workspace refs, not HTTP artifact URLs.
5. Frontend-friendly normalized dashboard summary and phase metrics are still future improvements.
6. Some older docs may still describe Agent 4 as pending; treat those as historical unless updated.

## Improvements To Consider

1. Add `GET /pipeline/{run_id}/artifacts` and artifact preview/download endpoints.
2. Add `GET /pipeline/{run_id}/summary` for frontend phase cards, counts, risk badges, and confidence metrics.
3. Add compact `GET /pipeline/{run_id}/timeline` for decision trail and logs.
4. Improve semantic grouping for open questions across Agent 3 and Agent 4 so humans see a small set of umbrella questions instead of every raw ambiguity.
5. Move any Agent 4 sample test dependencies out of `workspace/` and into committed test fixtures if those samples are allowed to be tracked.
6. Keep Phoenix as developer observability, but expose product logs through orchestrator APIs later.

## Validation Snapshot

Latest validation performed during Agent 4 integration:

```text
python scripts/check_orchestrator_layer.py
focused Agent 4 / HITL tests
focused orchestrator regression tests
full Docker pytest suite
```

Observed result:

```text
89 passed, 5 skipped
```

The skipped tests are Agent 4 sample tests that need local `workspace/input3` sample files. Runtime `workspace/` must not be committed.
