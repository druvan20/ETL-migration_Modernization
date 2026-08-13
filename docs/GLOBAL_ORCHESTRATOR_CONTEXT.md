# Global Orchestrator Context

## Purpose

The Global Orchestrator is the control plane for MMIS. It coordinates Agent 1 through Agent 5, human review gates, routing, persistence, API access, and observability.

It does not implement any agent's internal logic.

## What The Orchestrator Owns

- `MMISGlobalState`
- Runtime configuration
- LangGraph graph assembly
- Node wrappers
- Artifact reference ownership
- Protected global state validation
- HITL gate models and decisions
- Routing rules
- Structured errors
- Bootstrap and dev entry mode
- State persistence
- Pipeline API endpoints
- Smoke test/demo flow
- Orchestrator layer automation check

## What The Orchestrator Does Not Own

- Source parser internals.
- SQL parsing logic.
- Informatica/XML parsing logic.
- SSIS/XML parsing logic.
- Documentation generation content.
- Future-state recommendation logic.
- Architecture generation logic.
- PySpark/DAG/Terraform/test generation logic.

## Agent Entrypoint Contract

Each agent team should expose one stable entrypoint:

```python
from app.mmis_global_state import MMISGlobalState


def run(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

Contract rules:

- The function receives the current `MMISGlobalState`.
- The function returns an updated `MMISGlobalState`.
- The agent may read upstream artifact refs it depends on.
- The agent may write only the artifact refs it owns.
- The agent must write large outputs under `workspace/{run_id}/output/...`.
- The agent must store only artifact paths/refs in global state, not full generated content.
- The agent must not mutate orchestrator-owned fields such as `run_id`, `thread_id`, `status`, `mode`, `workspace_path`, `target_config`, `trace_context`, `gates`, `hitl_log`, `pipeline_run_history`, or `errors`.
- Micro-HITL belongs inside the agent, but global HITL gates belong to the orchestrator.
- If the agent cannot proceed, it should raise a clear exception and let the orchestrator wrapper record the structured error.

## Orchestrator Folder Structure

```text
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
  orchestrator.txt
```

## File Responsibilities

| File | Responsibility |
|---|---|
| `config.py` | Runtime config, gate settings, retry settings, workspace root. |
| `artifacts.py` | Artifact reference ownership map and node-level ownership enforcement. |
| `bootstrap.py` | Creates initial `MMISGlobalState` for full runs and single-agent dev runs. |
| `gates.py` | HITL decision schemas, feedback impact, amendments, gate application, and created/resolved timestamps. |
| `errors.py` | Structured orchestrator exceptions and error recording. |
| `nodes.py` | Thin LangGraph node wrappers with Phoenix spans, run-history events, entrypoint calls, and validation. |
| `routing.py` | Conditional routing after agents and HITL gates. |
| `graph.py` | Builds the global LangGraph flow. |
| `persistence.py` | Saves/loads `state.json`, writes `hitl_log.jsonl`, creates workspace folders. |
| `state_validation.py` | Protects orchestrator-owned state fields from accidental agent mutation. |

## Global State

The state model lives in:

```text
app/mmis_global_state.py
```

It contains:

- `run_id`
- `thread_id`
- `status`
- `mode`
- `entry_agent`
- `stop_after_agent`
- `workspace_path`
- `target_config`
- `trace_context`
- `gates`
- `hitl_log`
- `pipeline_run_history`
- `errors`
- artifact reference fields

The state deliberately avoids storing large generated documents or code.

The default `entry_agent` is `agent_1`. The older `ingestion` enum value remains only as a compatibility alias that resolves to `agent_1`, because Agent 1 owns source ingestion internally.

## Artifact Reference Ownership

Artifact references in `MMISGlobalState` are part of the cross-agent contract. Each agent may write only the fields it owns. Downstream agents may read earlier refs, but should not overwrite them. This ownership map is enforced by the orchestrator node wrapper through `app/Agents/orchestrator/artifacts.py`.

| State Field | Owning Node/Agent | Expected Artifact | Typical Location |
|---|---|---|---|
| `manifest_ref` | `agent_1` | Agent 1 ingestion/file inventory manifest for submitted legacy assets. | `workspace/{run_id}/output/docs/manifest/manifest.json` |
| `analysis_report_ref` | `agent_1` | Agent 1 downstream legacy analysis handoff package for Agent 2 and later agents. | `workspace/{run_id}/output/context/legacy_analysis_report.json` |
| `technical_spec_ref` | `agent_2` | Technical specification generated from Agent 1 analysis. | `workspace/{run_id}/output/docs/technical_spec*.md` |
| `functional_spec_ref` | `agent_2` | Functional/business specification generated from Agent 1 analysis. | `workspace/{run_id}/output/docs/functional_spec*.md` |
| `metadata_sidecar_ref` | `agent_2` | Structured metadata sidecar for docs, lineage, confidence, and review support. | `workspace/{run_id}/output/docs/metadata_sidecar.json` |
| `future_state_brief_ref` | `agent_3` | Future-state business/design brief and redesign flags. | `workspace/{run_id}/output/docs/future_state_brief.md` |
| `adrs_ref` | `agent_4` | Architecture decision records or ADR index. | `workspace/{run_id}/output/docs/adrs*.md` |
| `architecture_diagram_ref` | `agent_4` | Architecture/topology diagram artifact. | `workspace/{run_id}/output/docs/architecture*.mmd` |
| `diagram_ref` | `agent_4` | Compatibility/general diagram reference. Prefer `architecture_diagram_ref` for new architecture diagrams. | `workspace/{run_id}/output/docs/*diagram*` |
| `migration_plan_ref` | `agent_4` | Migration plan, rollback plan, validation strategy, and cutover guidance. | `workspace/{run_id}/output/docs/migration_plan.md` |
| `build_spec_ref` | `agent_4` | Build specification consumed by Agent 5 for implementation generation. | `workspace/{run_id}/output/manifest/build_spec.json` |
| `final_artifacts_ref` | `agent_5` | Final output manifest pointing to generated PySpark, DAGs, Terraform, tests, and deployment artifacts. | `workspace/{run_id}/output/manifest/output_manifest.json` |
| `tech_function_spec_ref` | `agent_2` | Temporary compatibility field for an earlier combined Agent 2 artifact. New work should prefer `technical_spec_ref` and `functional_spec_ref`. | `workspace/{run_id}/output/docs/*spec*` |

Rules:

- The orchestrator owns the field definitions and persistence.
- The owning node/agent owns the value written into its artifact ref fields.
- Non-owning agents may read prior refs, but should not overwrite them.
- Agents should write artifact files under `workspace/{run_id}/output/...` and store only the path/ref in `MMISGlobalState`.
- If an agent regenerates its output after rework, it may update its own refs to point to the new artifact version.
- Compatibility fields remain available for now so active agent development is not disrupted.

## Agent 1 Handoff

Agent 1 owns source ingestion internally. Agent 1 may write full audit/debug artifacts under `workspace/{run_id}/output/docs/...`.

The orchestrator-level handoff ref for downstream agents is:

```text
analysis_report_ref = workspace/{run_id}/output/context/legacy_analysis_report.json
```

Agent 2 and later agents should consume `analysis_report_ref` instead of reparsing legacy Informatica XML or depending on Agent 1 internals. Agent 1 may also write `workspace/{run_id}/output/context/migration_context.json`, but the current global state contract stores the primary handoff in `analysis_report_ref`.

## Graph Flow

The happy-path graph is:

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

The graph is built in:

```text
app/Agents/orchestrator/graph.py
```

## HITL Model

### Human Gateway

The Human Gateway is the mandatory review point after Agent 2.

It reviews:

- Agent 1 analysis output.
- Agent 2 technical spec.
- Agent 2 functional spec.
- LOW-confidence findings.
- Reviewer corrections and amendments.

### Macro Review Gateway

The global orchestrator uses one reusable macro review gateway after Agents 3, 4, and 5:

- `macro_review_gateway` with `review_phase=FUTURE_STATE` after Agent 3.
- `macro_review_gateway` with `review_phase=ARCHITECTURE` after Agent 4.
- `macro_review_gateway` with `review_phase=IMPLEMENTATION` after Agent 5.

The older `macro_gate_3`, `macro_gate_4`, and `macro_gate_5` names remain as compatibility aliases/docs only. New API/frontend work should use `macro_review_gateway` plus `review_phase`.

### Micro HITL

Micro-HITL is not owned by the global orchestrator. It belongs inside individual agents when the agent developer needs clarification during internal processing.

Example:

```text
Agent 4 needs to ask which target service should be used.
This is Micro-HITL inside Agent 4.
```

## Decision Types

Defined in `MMISGlobalState` and used by `gates.py`:

```text
APPROVE
REWORK
REJECT
ESCALATE
```

## Feedback Impact

Human feedback is mapped to the earliest affected agent:

| Feedback Impact | Route To |
|---|---|
| `SOURCE_ANALYSIS` | `agent_1` |
| `DOCUMENTATION` | `agent_2` |
| `FUTURE_STATE` | `agent_3` |
| `ARCHITECTURE` | `agent_4` |
| `IMPLEMENTATION` | `agent_5` |

This prevents stale downstream outputs.

Examples:

- Agent 4 review says a service choice is wrong: use `ARCHITECTURE`, route to `agent_4`.
- Agent 4 review says the whole target platform should be GCP and the future-state direction is wrong: use `FUTURE_STATE`, route to `agent_3`.
- Agent 5 review says architecture is wrong: use `ARCHITECTURE`, route to `agent_4`, then Agent 5 must regenerate after Agent 4 finishes.

## Routing Rules

Defined in:

```text
app/Agents/orchestrator/routing.py
```

Rules:

- Approved gate -> next node.
- Rework -> earliest affected agent.
- Reject -> failed.
- Escalate or pending -> pause/end marker.
- `stop_after_agent` -> completed for dev runs.

## Bootstrap And Dev Entry Mode

Defined in:

```text
app/Agents/orchestrator/bootstrap.py
```

Supports:

```python
create_dev_agent_state("agent_4", run_id="demo")
```

This creates:

```text
mode=dev
entry_agent=agent_4
stop_after_agent=agent_4
thread_id=dev_agent_4_demo
workspace_path=workspace/demo
```

This lets developers test one agent without waiting for upstream agents.

## API Endpoints

Defined in:

```text
app/routers/pipeline.py
```

Endpoints:

```text
POST /pipeline/start
GET /pipeline/{run_id}/status
POST /pipeline/{run_id}/hitl/{gate_id}/decision
POST /pipeline/{run_id}/resume
```

Current API behavior:

- Starts and persists state.
- Reads state.
- Applies HITL decisions.
- Executes the compiled async LangGraph from `/pipeline/start`.
- Resolves the next node and executes the compiled async LangGraph from `/pipeline/{run_id}/resume`.
- Agent 1 and Agent 2 are wired. Agents 3-5 still need real entrypoints, so use `stop_after_agent="agent_1"` for Agent 1-only API tests or `stop_after_agent="agent_2"` for Agent 1 plus Agent 2 integration tests.

## Observability

Phoenix/OpenTelemetry is used through:

```text
app/observability/tracing.py
```

Each node wrapper uses:

```python
agent_span(...)
set_span_attributes(...)
```

There is a local no-op fallback in `nodes.py` if observability dependencies are missing outside Docker.

## Orchestrator Layer Check

Run this before review or before wiring real agent entrypoints:

```powershell
python scripts/check_orchestrator_layer.py
```

Run it from an environment with project dependencies installed, or install them first with `python -m pip install -r requirements.txt`.

This validates:

- Python compilation for `app/` and `tests/`.
- Required Python dependencies.
- Orchestrator module imports.
- Graph node names and happy-path flow metadata.
- Bootstrap, workspace creation, state persistence, and state reload.
- HITL rework, reject, and escalate routing.
- Gate `created_at` preservation after review decisions.
- Artifact reference ownership enforcement.
- Protection for orchestrator-owned global state fields.

If `pytest` is installed in the active environment, run the extended check:

```powershell
python scripts/check_orchestrator_layer.py --with-pytest
```
