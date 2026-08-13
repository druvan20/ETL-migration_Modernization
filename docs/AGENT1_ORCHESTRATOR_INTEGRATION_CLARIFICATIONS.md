# Agent 1 Orchestrator Integration Clarifications

## Purpose

This document captures the current doubts, contract mismatches, required fixes,
and post-pull checklist for integrating Agent 1, the Analyse Code Agent, with
the high-level MMIS orchestrator.

Agent 1 code can be pulled into the `integration/agent1-orchestrator` branch for
inspection and integration work. Agent 1 integration is not complete until the
contract mismatches below are fixed and validated.

## Current Status

- High-level orchestrator scaffolding is ready.
- The orchestrator graph starts at `agent_1` because Agent 1 owns ingestion
  internally.
- Agent 1's filled questionnaire is useful for integration planning.
- Agent 1 implementation code has not yet been reviewed in this branch.
- The issues below can be fixed after pulling Agent 1 code, but must be fixed
  before final Agent 1 integration approval.

## Main Integration Concerns

### 1. Async Entrypoint

Agent 1 reports this orchestrator entrypoint:

```python
async def run_agent(global_state: MMISGlobalState) -> MMISGlobalState:
    ...
```

The orchestrator should support async agent node execution instead of forcing
Agent 1 to expose a sync-only wrapper.

Expected integration direction:

```python
result = entrypoint(state)
if inspect.isawaitable(result):
    updated_state = await result
else:
    updated_state = result
```

This is acceptable for Agent 1 integration. The remaining concerns are path,
artifact reference, protected state, and input contract alignment.

### 2. Workspace Path

Agent 1 questionnaire mentions writing shared output under:

```text
workspace/output/...
```

The orchestrator contract requires run-scoped output:

```text
workspace/{run_id}/output/...
```

Agent 1 should use:

```python
run_workspace = Path(state.workspace_path)
output_root = run_workspace / "output"
```

Agent 1 should not use a global shared output root such as:

```python
output_root = Path("workspace/output")
```

Required output locations:

```text
workspace/{run_id}/output/context/legacy_analysis_report.json
workspace/{run_id}/output/context/migration_context.json
workspace/{run_id}/output/context/history/<report_id>_legacy_analysis_report.json
workspace/{run_id}/output/docs/manifest/manifest.json
workspace/{run_id}/output/docs/manifest/<report_id>_manifest.json
workspace/{run_id}/output/docs/json/<report_id>.json
workspace/{run_id}/output/docs/readme/<report_id>.md
workspace/{run_id}/output/docs/readme/open_questions.md
```

Agent 1 must not clear shared `workspace/` output. If cleanup is needed, it
should be limited to the current run workspace or Agent 1-owned output folders
inside `workspace/{run_id}/output/...`.

### 3. `analysis_report_ref`

The orchestrator expects:

```text
state.analysis_report_ref = workspace/{run_id}/output/context/legacy_analysis_report.json
```

Agent 1's direct API response currently describes `analysis_report_ref` as a
full audit JSON path:

```text
workspace/output/docs/json/lar_<run_id>_<suffix>.json
```

That must be corrected for orchestrator integration.

The full JSON report may still be generated, but it should be treated as an
audit/debug artifact:

```text
workspace/{run_id}/output/docs/json/lar_<run_id>_<suffix>.json
```

The downstream handoff reference in global state must point to:

```text
workspace/{run_id}/output/context/legacy_analysis_report.json
```

### 4. Protected Global State

Agent 1 mentions statuses such as:

```text
DOCUMENTING
PENDING_REVIEW
FAILED
```

In the high-level orchestrator, `status` is orchestrator-owned protected state.
Agent 1 must not mutate it.

Agent 1 may update only its owned artifact refs:

```text
manifest_ref
analysis_report_ref
```

Agent 1 must not mutate orchestrator-owned fields such as:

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

Expected behavior:

- On success, Agent 1 returns state with `manifest_ref` and
  `analysis_report_ref` updated.
- On technical failure, Agent 1 raises a clear exception and lets the
  orchestrator wrapper record the structured error.
- On low confidence or review-needed findings, Agent 1 stores those signals in
  `legacy_analysis_report.json`, for example in `open_questions`,
  `coverage_metrics`, and `low_confidence_business_rules`.

### 5. Input Mapping

Agent 1's standalone API accepts top-level request fields:

```text
run_id
pipeline_name
source_system
source
```

The orchestrator call should derive those from `MMISGlobalState`:

| Direct API field | Orchestrator source |
|---|---|
| `run_id` | `state.run_id` |
| `pipeline_name` | `state.target_config["pipeline_name"]` |
| `source_system` | `state.target_config["source_system"]` |
| `source` | `state.target_config["source"]` |

Example `state.target_config`:

```python
{
    "pipeline_name": "informatica_sample",
    "source_system": "Informatica",
    "source": {
        "type": "github",
        "repo_url": "https://github.com/HassanHosny2001/ETL-Informatica.git",
        "branch": "main",
        "include_globs": ["*.xml", "**/*.xml"],
        "exclude_globs": ["**/*.csv", "**/data/**"],
    },
}
```

Agent 1's orchestrator entrypoint should not require the standalone API payload
shape directly. It should build any internal request model from `state.run_id`,
`state.workspace_path`, and `state.target_config`.

## Expected Final Agent 1 Orchestrator Contract

Agent 1 should expose an orchestrator-callable entrypoint, preferably:

```python
async def run_agent(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

The orchestrator may wire this entrypoint directly if async node execution is
enabled.

Agent 1 may read:

```text
state.run_id
state.workspace_path
state.target_config
state.trace_context
```

Agent 1 must write files under:

```text
state.workspace_path/output/...
```

Agent 1 may update only:

```text
state.manifest_ref
state.analysis_report_ref
```

Required final refs:

```text
state.manifest_ref = state.workspace_path/output/docs/manifest/manifest.json
state.analysis_report_ref = state.workspace_path/output/context/legacy_analysis_report.json
```

Agent 1 should raise exceptions for technical failures and should store
confidence, review, and low-confidence signals inside artifact files rather than
mutating orchestrator-owned state.

## Post-Pull Integration Checklist

After pulling or merging Agent 1 code into `integration/agent1-orchestrator`:

- [ ] Inspect the real Agent 1 entrypoint path and function name.
- [ ] Confirm whether the entrypoint is async or sync.
- [ ] Wire Agent 1 in `app/Agents/orchestrator/nodes.py`.
- [ ] Confirm Agent 1 reads source input from `state.target_config`.
- [ ] Patch any `workspace/output/...` writes to use
      `state.workspace_path/output/...`.
- [ ] Patch `analysis_report_ref` to point to
      `state.workspace_path/output/context/legacy_analysis_report.json`.
- [ ] Patch `manifest_ref` to point to
      `state.workspace_path/output/docs/manifest/manifest.json`.
- [ ] Remove or adapt any Agent 1 mutations of `state.status`.
- [ ] Confirm Agent 1 does not mutate protected orchestrator-owned fields.
- [ ] Confirm Agent 1 raises clear exceptions for technical failures.
- [ ] Confirm low-confidence findings and review signals are stored in
      `legacy_analysis_report.json`.
- [ ] Run `python scripts/check_orchestrator_layer.py`.

## Approval Rule

The Agent 1 branch may be pulled before these mismatches are fixed.

Agent 1 integration must not be considered complete until:

- output paths are run-scoped under `workspace/{run_id}/output/...`;
- `analysis_report_ref` points to `legacy_analysis_report.json`;
- Agent 1 updates only `manifest_ref` and `analysis_report_ref`;
- Agent 1 does not mutate protected global state;
- source input is mapped from `state.run_id` and `state.target_config`;
- the orchestrator check passes.
