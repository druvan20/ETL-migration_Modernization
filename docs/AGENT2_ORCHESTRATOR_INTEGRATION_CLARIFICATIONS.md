# Agent 2 Orchestrator Integration Clarifications

## Summary

This document captures the current integration notes for connecting Agent 2, the Document Code Agent, to the high-level MMIS orchestrator.

Original pre-integration state:

- `integration/agent2-orchestrator` is based on `integration/agent1-orchestrator`.
- Agent 1 is already wired and runtime-tested through the high-level orchestrator.
- Agent 2 implementation is available from the Agent 2 developer on branch `agent_2`.
- Agent 2 is integratable, but the orchestrator adapter and path contract must be fixed before final approval.

Current integration status:

- Agent 2 code has been brought into `integration/agent2-orchestrator`.
- An orchestrator adapter exists at `app/Agents/document_code_agent/agent.py::run`.
- `agent_2_node` is wired to the Agent 2 adapter.
- Agent 2 orchestrator output is scoped under `workspace/{run_id}/output/docs/document_code_agent/...`.
- Agent 2 updates only Agent 2-owned artifact refs.
- Docker validation and Agent 2 tests pass.

## Agent 2 Responsibility

Agent 2 consumes Agent 1's legacy analysis output and produces:

- Technical specification markdown.
- Functional specification markdown.
- Technical specification JSON.
- Functional specification JSON.
- Metadata sidecar JSON.
- Open-question, HITL, readiness, traceability, and confidence signals for human review and downstream agents.

## Current Agent 2 Entrypoints

Agent 2 currently does not expose the orchestrator-native entrypoint:

```python
def run(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

Known current entrypoints:

- Python callable: `app/Agents/document_code_agent/agent.py::run_document_code_agent(analysis_package_path)`
- CLI: `python -m document_code_agent.run <legacy_analysis_report.json>`
- API: `POST /agent2/document-code/run`

The orchestrator integration must add an adapter that accepts `MMISGlobalState`, reads `state.analysis_report_ref`, invokes the internal Agent 2 callable, and returns an updated `MMISGlobalState`.

## Main Integration Concerns

### 1. Entrypoint Mismatch

Agent 2 currently accepts an explicit analysis package path, not global state.

Expected orchestrator behavior:

```python
def run(state: MMISGlobalState) -> MMISGlobalState:
    if not state.analysis_report_ref:
        raise ValueError("analysis_report_ref is required for Agent 2")
    ...
```

Required fix after pulling Agent 2 code:

- Add an orchestrator adapter under the Agent 2 package.
- Wire `agent_2_node` in `app/Agents/orchestrator/nodes.py` to call the adapter.
- Keep the existing standalone API/CLI if useful, but do not make the high-level orchestrator call the standalone API internally.

### 2. Protected State Mutation Risk

The Agent 2 questionnaire sample adapter updates these fields:

- `status`
- `entry_agent`
- `pipeline_run_history`

In the high-level orchestrator, these fields are protected and owned by the orchestrator wrapper.

Agent 2 must not directly mutate:

- `run_id`
- `thread_id`
- `status`
- `mode`
- `entry_agent`
- `stop_after_agent`
- `workspace_path`
- `target_config`
- `trace_context`
- `human_reviewer_pool`
- `gates`
- `hitl_log`
- `pipeline_run_history`
- `errors`

Required adapter behavior:

- Return a copied or updated `MMISGlobalState`.
- Update only Agent 2-owned artifact refs.
- Raise exceptions for technical failures.
- Store review/readiness details inside Agent 2 artifacts, especially `metadata_sidecar.json`.

### 3. Agent 2-Owned Global State Fields

Agent 2 may update only these existing artifact reference fields:

```python
technical_spec_ref
functional_spec_ref
metadata_sidecar_ref
tech_function_spec_ref
```

These refs are already owned by `agent_2` in the orchestrator artifact ownership map.

Agent 2 should not update Agent 1 refs such as:

```python
manifest_ref
analysis_report_ref
```

Agent 2 should not update Agent 3-5 refs.

### 4. Output Workspace Path Mismatch

Agent 2 currently writes generated files under root-level output paths like:

```text
outputs/document_code_agent/artifacts/{pipeline_id}/v{version}/...
outputs/document_code_agent/checkpoints/...
outputs/document_code_agent/traces/...
outputs/document_code_agent/hitl_answers/...
```

For orchestrator integration, generated runtime output must be scoped by run:

```text
workspace/{run_id}/output/...
```

Recommended Agent 2 orchestrator output layout:

```text
workspace/{run_id}/output/docs/document_code_agent/artifacts/{pipeline_id}/v{version}/technical_spec_v{version}.md
workspace/{run_id}/output/docs/document_code_agent/artifacts/{pipeline_id}/v{version}/functional_spec_v{version}.md
workspace/{run_id}/output/docs/document_code_agent/artifacts/{pipeline_id}/v{version}/technical_spec_v{version}.json
workspace/{run_id}/output/docs/document_code_agent/artifacts/{pipeline_id}/v{version}/functional_spec_v{version}.json
workspace/{run_id}/output/docs/document_code_agent/artifacts/{pipeline_id}/v{version}/metadata_sidecar.json
workspace/{run_id}/output/docs/document_code_agent/checkpoints/...
workspace/{run_id}/output/docs/document_code_agent/traces/...
workspace/{run_id}/output/docs/document_code_agent/hitl_answers/...
```

Root-level `outputs/` should remain treated as standalone Agent 2 runtime output only and must not be used by the orchestrator path.

### 5. Status Mapping

Agent 2 reports statuses such as:

```text
AWAITING_APPROVAL
```

The current global orchestrator `RunStatus` values are:

```text
INITIALISED
INGESTING
ANALYSING
DOCUMENTING
PENDING_REVIEW
DESIGNING
PLANNING
GENERATING
BLOCKED
COMPLETED
FAILED
```

The adapter should not set global status directly.

Expected behavior:

- Orchestrator wrapper sets `DOCUMENTING` when Agent 2 starts.
- Human gateway or routing logic moves the run toward review.
- Agent 2 stores `AWAITING_APPROVAL`, readiness blockers, open questions, and Agent 3 readiness inside `metadata_sidecar.json`.

### 6. HITL Ownership

Agent 2 exposes its own HITL answer endpoint:

```text
POST /agent2/document-code/runs/{run_id}/hitl-answers
```

In the high-level orchestrator, HITL gates are orchestrator-owned.

Expected integration behavior:

- Agent 2 emits open questions and readiness blockers in artifacts.
- Orchestrator owns gate creation, routing, approval, and HITL audit state.
- Agent 2 should not mutate `gates` or `hitl_log`.
- If the standalone HITL endpoint is retained, it should be treated as Agent 2-local traceability, not the source of truth for global HITL.

### 7. Technical And Functional JSON Refs

Agent 2 produces separate JSON specs:

- `technical_spec_v{version}.json`
- `functional_spec_v{version}.json`

The current global state does not have separate fields for those JSON files.

Expected integration behavior:

- Keep markdown refs in `technical_spec_ref` and `functional_spec_ref`.
- Keep sidecar ref in `metadata_sidecar_ref`.
- Put JSON spec paths inside `metadata_sidecar.json`.
- Use `tech_function_spec_ref` only as a compatibility pointer if older downstream logic expects it.

### 8. Input Contract

Agent 2 requires:

```python
state.analysis_report_ref
```

Optional context:

```python
state.run_id
state.workspace_path
state.target_config
state.trace_context
```

Required adapter checks:

- `analysis_report_ref` must be present.
- Resolved input path must exist.
- Input must be valid JSON.
- Agent 2 should raise a clear exception if input is missing or malformed.

## Expected Final Agent 2 Orchestrator Contract

Agent 2 adapter should:

- Read `state.analysis_report_ref`.
- Read `state.workspace_path`.
- Use `state.run_id` for output scoping and correlation.
- Optionally read `state.target_config` and `state.trace_context`.
- Write all orchestrator-run outputs under `state.workspace_path/output/...`.
- Update only:
  - `technical_spec_ref`
  - `functional_spec_ref`
  - `metadata_sidecar_ref`
  - `tech_function_spec_ref`
- Raise exceptions for technical failures.
- Store confidence, open questions, HITL readiness, Agent 3 readiness, traceability, token usage, and JSON spec refs inside artifacts.
- Avoid direct mutation of orchestrator-owned state fields.

## Post-Pull Integration Checklist

After pulling Agent 2 code into `integration/agent2-orchestrator`:

- Inspect actual Agent 2 package layout under `app/Agents/document_code_agent/`.
- Confirm callable path for `run_document_code_agent`.
- Add an orchestrator adapter that accepts `MMISGlobalState`.
- Patch output directories to use `state.workspace_path/output/...`.
- Prevent protected state mutation.
- Map generated markdown refs to `technical_spec_ref` and `functional_spec_ref`.
- Map generated sidecar ref to `metadata_sidecar_ref`.
- Keep JSON spec refs inside the sidecar.
- Wire `agent_2_node` in `app/Agents/orchestrator/nodes.py`.
- Decide whether `stop_after_agent="agent_2"` should be used for Agent 1 + Agent 2 integration tests.
- Run:

```powershell
python scripts/check_orchestrator_layer.py
```

- Run Docker validation:

```powershell
docker compose run --rm mmis-api python scripts/check_orchestrator_layer.py
```

- Test orchestrator API with `stop_after_agent="agent_2"` after Agent 2 is wired.

## Must Be Fixed Before Final Agent 2 Approval

- Orchestrator adapter exists and is wired.
- Agent 2 writes under `workspace/{run_id}/output/...`.
- Agent 2 does not mutate protected global state.
- Agent 2 updates only Agent 2-owned artifact refs.
- `metadata_sidecar_ref` points to the generated sidecar under the run workspace.
- Technical and functional docs are generated and referenced.
- Missing analysis report produces a clear failure.
- Docker orchestrator validation passes.
- End-to-end orchestrator run from Agent 1 to Agent 2 succeeds.

## Can Be Fixed After Pulling Agent 2 Code

- Exact adapter file location.
- Exact internal callable import path.
- Output directory patching.
- Standalone API registration decision.
- Additional tests for Agent 2 refs and protected-state enforcement.
- Metadata sidecar schema alignment for downstream Agent 3 consumption.

## Do Not Commit

- `.env`
- Real API keys
- `workspace/` runtime outputs
- Root `outputs/` runtime outputs
- Agent-generated checkpoints, traces, HITL answers, or artifacts from local/manual test runs
