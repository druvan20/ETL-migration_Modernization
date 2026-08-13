# MMIS Project Context

## Purpose

MMIS, the Migration and Modernization Intelligence System, is a multi-agent AI system for migrating legacy ETL pipelines into modern cloud-native data pipelines.

The system takes legacy ETL assets, understands them, documents them, designs a future-state architecture, and generates implementation artifacts such as PySpark jobs, Airflow DAGs, Terraform modules, and tests.

## Core Problem

Enterprise ETL migration is usually manual and slow. Engineers inspect legacy SQL, Informatica, SSIS, PL/SQL, Python, shell scripts, scheduling patterns, comments, and configuration files by hand. Business rules are often buried across many artifacts.

MMIS aims to make this process repeatable, traceable, confidence-scored, human-reviewable, and resumable.

## System Goals

- Analyze legacy ETL code and configuration using read-only source access.
- Extract sources, targets, transformations, dependencies, lineage, business rules, and confidence signals.
- Generate technical and functional documentation.
- Pause for human review where business correctness matters.
- Recommend a future-state design.
- Generate target architecture, migration plan, diagrams, validation strategy, and build spec.
- Generate deployable implementation artifacts.
- Track state, decisions, artifacts, errors, and reviews through a lightweight global state object.

## Agent Model

MMIS uses five specialized agents:

| Agent | Name | Responsibility |
|---|---|---|
| Agent 1 | Analyse Code Agent | Owns source ingestion and legacy analysis. Produces manifests, lineage, confidence, open questions, and the downstream `legacy_analysis_report.json` handoff. |
| Agent 2 | Document Code Agent | Generates technical and functional specifications from Agent 1 analysis. |
| Agent 3 | Business Analysis Agent | Produces future-state design, redesign flags, and business migration recommendations. |
| Agent 4 | Architecture Agent | Produces migration plan, topology, diagrams, ADRs, IAM/rollback/validation strategy, and build spec. |
| Agent 5 | ETL Developer Agent | Generates PySpark, Airflow DAGs, Terraform, tests, and final output manifest. |

Agents should not directly call each other. Each agent integrates with the high-level orchestrator through the shared global state contract.

## Global Orchestrator Role

The Global Orchestrator is the top-level control plane. It does not own agent internals. It owns:

- Global state.
- Graph flow.
- Node wrappers.
- Agent handoff contracts.
- HITL gates.
- Routing and rework paths.
- Persistence.
- API endpoints.
- Structured error recording.
- Artifact reference ownership enforcement.
- Protection for orchestrator-owned state fields.
- Phoenix/OpenTelemetry observability integration at node level.

## Current Technology Stack

| Area | Current Choice |
|---|---|
| API | FastAPI |
| State model | Pydantic |
| Orchestration | LangGraph |
| Observability | Phoenix/OpenTelemetry |
| Runtime packaging | Docker / Docker Compose |
| Testing | pytest plus `scripts/check_orchestrator_layer.py` |
| Persistence MVP | `state.json` and `hitl_log.jsonl` |

## Current Happy-Path Flow

Agent 1 owns ingestion internally, so the active high-level graph starts at Agent 1:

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

The older `ingestion` enum/node concept remains only as a compatibility alias that resolves to `agent_1`.
The older `macro_gate_3`, `macro_gate_4`, and `macro_gate_5` names remain as compatibility aliases/docs only. The active graph uses one reusable `macro_review_gateway` with `current_review_phase` set to `FUTURE_STATE`, `ARCHITECTURE`, or `IMPLEMENTATION`.

## Repository Folder Structure

```text
ETL_Migration_Intelligence_System/
  app/
    main.py
    mmis_global_state.py

    observability/
      __init__.py
      tracing.py

    routers/
      __init__.py
      pipeline.py

    Agents/
      analyse_code_agent/
        agent1.txt

      document_code_agent/
        agent2.txt

      business_analysis_agent/
        agent3.txt

      architecture_agent/
        agent4.txt

      etl_developer_agent/
        agent5.txt

      orchestrator/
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
        orchestrator.txt

  docs/
    GLOBAL_ORCHESTRATOR_CONTEXT.md
    MMIS_PROJECT_CONTEXT.md
    ORCHESTRATOR_IMPLEMENTATION_STATUS.md
    about_agent1_questionnaire.md
    about_agent2_questionnaire.md
    about_agent3_questionnaire.md
    about_agent4_questionnaire.md
    about_agent5_questionnaire.md

  scripts/
    check_orchestrator_layer.py

  tests/
    test_artifact_ownership.py
    test_gate_routing_and_persistence.py
    test_orchestrator_smoke.py

  workspace/
    ref_run_id/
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

  Dockerfile
  docker-compose.yml
  requirements.in
  requirements.txt
```

## Runtime Workspace Structure

For each run, the orchestrator creates:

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

Agent 1 writes its downstream handoff package here:

```text
workspace/{run_id}/output/context/legacy_analysis_report.json
```

The orchestrator stores that path in:

```text
MMISGlobalState.analysis_report_ref
```

## Important Design Rules

- Global state should stay lightweight.
- Large outputs should live in files under `workspace/{run_id}/output/...`.
- `MMISGlobalState` should store references to artifacts, not full artifacts.
- Artifact reference ownership is defined in `docs/GLOBAL_ORCHESTRATOR_CONTEXT.md` and enforced in `app/Agents/orchestrator/artifacts.py`.
- Agent developers own agent logic.
- The orchestrator owns graph, routing, state, persistence, errors, gates, API surfaces, and cross-agent contracts.
- Agents may read upstream artifact refs, but may write only their owned artifact refs.
- Agents must not mutate orchestrator-owned state fields such as `run_id`, `thread_id`, `mode`, `workspace_path`, `gates`, `hitl_log`, `pipeline_run_history`, or `errors`.
- HITL feedback should be expressed in user/business language and mapped internally to the earliest affected agent.

## Agent Integration Contract

Each agent team should expose:

```python
from app.mmis_global_state import MMISGlobalState


def run(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

The orchestrator wrapper calls this function, validates state safety, records spans/events/errors, and routes to the next node or HITL gate.

## HITL And Rework Routing

Human decisions are:

```text
APPROVE
REWORK
REJECT
ESCALATE
```

Feedback impact maps to the earliest affected agent:

| Feedback Impact | Route To |
|---|---|
| `SOURCE_ANALYSIS` | `agent_1` |
| `DOCUMENTATION` | `agent_2` |
| `FUTURE_STATE` | `agent_3` |
| `ARCHITECTURE` | `agent_4` |
| `IMPLEMENTATION` | `agent_5` |

Example: if Agent 4 architecture review says the target platform should be GCP and the future-state direction is wrong, route to `agent_3`. If only an architecture service choice is wrong, route to `agent_4`.

## Current Validation Command

Run this before review or integration work:

```powershell
python scripts/check_orchestrator_layer.py
```

If dependencies are not installed locally, run inside Docker:

```powershell
docker compose run --rm mmis-api python scripts/check_orchestrator_layer.py
```

This validates compile/imports, graph metadata, bootstrap/persistence, HITL routing, artifact ownership, and protected state validation.
