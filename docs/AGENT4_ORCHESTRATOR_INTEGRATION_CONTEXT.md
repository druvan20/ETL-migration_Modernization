# Agent 4 Orchestrator Integration Context

## Purpose

This document stores the Agent 4 developer README notes and the orchestrator-specific integration cautions before wiring Agent 4 into the high-level MMIS orchestrator.

Use this as the working context for `integration/agent4-orchestrator`.

## Source Context

Agent 4 developer provided a README for:

```text
Architecture Agent - Agent 4
```

Agent 4 responsibility:

```text
Create the migration architecture package from upstream Agent 1, Agent 2, and Agent 3 artifacts.
Generate migration plan, architecture artifacts, build spec, and Agent 5 handoff artifacts.
```

Agent 4 must be called by the high-level orchestrator. It should not directly call Agent 1, Agent 2, Agent 3, or Agent 5.

## Current Integration Baseline

Current branch:

```text
integration/agent4-orchestrator
```

Current working runtime before Agent 4 code is pulled:

```text
agent_1 -> agent_2 -> human_gateway -> agent_3 -> macro_review_gateway(FUTURE_STATE) -> agent_4 placeholder
```

Agent 1, Agent 2, Agent 3, Human Gateway, Macro Review Gateway, and Agent 3 open questions are already integrated and Docker-validated.

## Agent 4 Important Entrypoints

The Agent 4 README says the orchestrator integration should use:

```python
from app.Agents.architecture_agent.graph import build_graph
from app.Agents.architecture_agent.state import build_initial_agent4_state
from app.Agents.architecture_agent.tools.checkpointing import (
    default_checkpoint_path,
    open_sqlite_checkpointer,
)
```

Expected integration shape from Agent 4 README:

```python
initial_state = build_initial_agent4_state(global_state)
initial_state["hitl_mode"] = "interrupt_payload"

checkpoint_path = default_checkpoint_path(
    global_state.run_id,
    global_state.workspace_path,
)

config = {
    "recursion_limit": 60,
    "configurable": {
        "thread_id": global_state.thread_id or f"agent_4::{global_state.run_id}",
    },
}

with open_sqlite_checkpointer(checkpoint_path) as checkpointer:
    graph = build_graph(
        global_state.run_id,
        checkpointer=checkpointer,
        interrupt_before=["hitl_review"],
    )
    state = graph.invoke(initial_state, config)
```

## Required Inputs From MMISGlobalState

Required:

```text
run_id
workspace_path
analysis_report_ref
future_state_brief_ref
technical_spec_ref + functional_spec_ref
```

Fallback:

```text
tech_function_spec_ref
```

Optional:

```text
manifest_ref
target_config
trace_context
human_reviewer_pool
thread_id
```

Important Agent 4 requirement:

```text
Agent 4 reads JSON input artifacts only.
Do not pass Markdown files as upstream refs.
```

This is a key integration risk because Agent 2 state refs may point to Markdown artifacts depending on current adapter behavior. The Agent 4 adapter may need to resolve sibling JSON files or use `metadata_sidecar_ref`.

## Expected Agent 4 Outputs

Draft/intermediate artifacts are written before HITL approval. Common files include:

```text
canonical_upstream_inputs.json
manifest.json
migration_blueprint.json
phased_plan_fragment.md
env_topology_fragment.md
implementation_readiness_fragment.md
diagrams_fragment.json
safety_fragment.md
architecture_reasoning.md
migration_plan_draft_iter_XX.md
review_manifest_iter_XX.json
migration_plan_draft.md
review_manifest.json
```

Final approved artifacts are expected under:

```text
{workspace_path}/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/final
```

Final files:

```text
migration_blueprint.json
architecture_decision_records.md
migration_plan.md
build_spec.json
architecture_diagram.mmd
diagrams.json
final_artifacts_manifest.json
```

## Sample Output Files Received

The Agent 4 developer shared a complete approved output package from:

```text
run_id = input3_full_llm_manual
thread_id = agent_4::input3_full_llm_manual
```

Files shared:

```text
migration_blueprint.json
migration_plan.md
final_artifacts_manifest.json
diagrams.json
build_spec.json
architecture_diagram.mmd
architecture_decision_records.md
final global-state JSON after Agent 4 run
```

This sample is useful for integration because it confirms:

```text
1. Final artifact file names and formats.
2. Final artifact ref names Agent 4 writes.
3. Agent 5 handoff shape through build_spec.json.
4. Diagram payload shape through diagrams.json and architecture_diagram.mmd.
5. Internal Agent 4 review history shape.
6. The developer's final-state mutation behavior.
```

The sample final manifest contains:

```json
{
  "artifact_type": "agent_4_final_artifacts_manifest",
  "status": "approved",
  "final_artifacts": {
    "adrs_ref": "workspace/input3_full_llm_manual/output/docs/architecture_agent/artifacts/input3_full_llm_manual/v1/final/architecture_decision_records.md",
    "architecture_diagram_ref": "workspace/input3_full_llm_manual/output/docs/architecture_agent/artifacts/input3_full_llm_manual/v1/final/architecture_diagram.mmd",
    "build_spec_ref": "workspace/input3_full_llm_manual/output/docs/architecture_agent/artifacts/input3_full_llm_manual/v1/final/build_spec.json",
    "diagram_ref": "workspace/input3_full_llm_manual/output/docs/architecture_agent/artifacts/input3_full_llm_manual/v1/final/diagrams.json",
    "final_artifacts_ref": "workspace/input3_full_llm_manual/output/docs/architecture_agent/artifacts/input3_full_llm_manual/v1/final/final_artifacts_manifest.json",
    "migration_blueprint_ref": "workspace/input3_full_llm_manual/output/docs/architecture_agent/artifacts/input3_full_llm_manual/v1/final/migration_blueprint.json",
    "migration_plan_ref": "workspace/input3_full_llm_manual/output/docs/architecture_agent/artifacts/input3_full_llm_manual/v1/final/migration_plan.md"
  }
}
```

The developer note says Agent 4 updates:

```text
adrs_ref
architecture_diagram_ref
diagram_ref
migration_plan_ref
build_spec_ref
manifest_ref, only if manifest is not already present
```

So the orchestrator adapter should prefer this narrower update contract unless we explicitly decide to allow Agent 4 to write `final_artifacts_ref`.

### Sample Final State Behavior

The shared final-state JSON shows Agent 4 currently returns or persists these additional global-state changes:

```text
status = GENERATING
entry_agent = agent_5
workspace_path = workspace
manifest_ref = workspace/input3_full_llm_manual/output/docs/manifest.json
final_artifacts_ref = workspace/input3_full_llm_manual/output/docs/architecture_agent/artifacts/input3_full_llm_manual/v1/final/final_artifacts_manifest.json
```

For high-level orchestrator integration, treat these as adapter concerns:

```text
status and entry_agent are protected and must be restored/owned by the orchestrator wrapper.
workspace_path must stay as workspace/{run_id} in high-level orchestrator state.
manifest_ref may be filled by Agent 4 only when missing, but Agent 1 normally owns/populates it.
final_artifacts_ref should not be written by Agent 4 unless we explicitly change ownership.
```

The sample also shows an Agent 4 internal gate:

```text
gate_id = agent_4_review::input3_full_llm_manual
status = PASSED
reviewer = shrey
decision = approved
feedback_impact = approved_final_architecture_plan
target_agent = agent_4
```

In the high-level orchestrator, this internal gate should not replace:

```text
macro_review_gateway(review_phase=ARCHITECTURE)
```

### Sample HITL Review History

The sample `hitl_log` contains two rejected review iterations and one approved final decision.

Important reviewer feedback from the sample:

```text
Agent 4 must stay focused only on data pipeline / ETL migration.
Do not plan migration of UI, service endpoints, authentication modules, CICS runtime behavior, or application modernization concerns unless they directly affect data pipeline contracts.
Use Agent 3 target guidance more directly: GCP Dataproc + BigQuery + Cloud Composer.
Keep sizing, FinOps, SLA, volume, schedule, retention, and final approval HITL-gated.
Safety and rollback should focus on ETL rollback: reruns, checkpoints, backup/snapshot strategy, target table rollback, quarantine handling, reconciliation failure handling, disabling schedules, restoring previous target dataset versions, and keeping legacy outputs available during parallel run.
```

This is useful for rework routing. If the high-level macro review sends `feedback_impact=ARCHITECTURE`, the latest HITL notes should be passed into Agent 4 as rework context.

### Sample Build Spec Contract For Agent 5

The sample `build_spec.json` confirms that Agent 5 should consume implementation units with fields like:

```text
build_spec_version
implementation_units[*].unit_id
implementation_units[*].pipeline_id
implementation_units[*].source_jobs
implementation_units[*].source_files
implementation_units[*].business_rule_ids
implementation_units[*].schema_refs
implementation_units[*].transformation_step_ids
implementation_units[*].target_components
implementation_units[*].target_services
implementation_units[*].inputs
implementation_units[*].outputs
implementation_units[*].implementation_prerequisites
implementation_units[*].hitl_prerequisites
implementation_units[*].acceptance_criteria
implementation_units[*].validation_checks
implementation_units[*].expected_artifact_types
```

Adapter/test implication:

```text
build_spec_ref must point to JSON.
Agent 5 should be routed only after build_spec_ref exists and points to a readable build_spec.json.
```

The sample implementation units preserve exact source identities such as:

```text
pipeline_id = COBOL-repo-005-agent3-manual-test
source_jobs = DRIVER2, GETBAL, ...
```

Agent 4 integration tests should verify source job identity is not lost if we add a lightweight fixture.

### Sample Diagram Contract

The sample includes both:

```text
architecture_diagram.mmd
diagrams.json
```

`architecture_diagram.mmd` contains a Mermaid `flowchart LR` overview.

`diagrams.json` contains multiple named Mermaid strings:

```text
architecture_overview
phase_P1
phase_P2
phase_P3
phase_P4
```

Adapter implication:

```text
architecture_diagram_ref -> architecture_diagram.mmd
diagram_ref -> diagrams.json
```

Frontend implication:

```text
Architecture preview can render architecture_diagram_ref as Mermaid.
Detailed phase diagrams can read diagram_ref when an artifact preview endpoint exists.
```

### Sample Blueprint Contract

The sample `migration_blueprint.json` includes:

```text
blueprint_version
future_state_constraints
job_phase_assignments[*]
phases.P1/P2/P3/P4
```

This file is important for Agent 5, but there is currently no dedicated `migration_blueprint_ref` in `MMISGlobalState`.

Integration options:

```text
Option A: leave migration_blueprint.json inside the versioned final Agent 4 folder and include it in final_artifacts_manifest.json.
Option B: add a new migration_blueprint_ref field to MMISGlobalState later.
```

Conservative first choice:

```text
Do not add a new global state field for Agent 4 unless Agent 5 integration requires it.
```

### Sample ADR Contract

The sample `architecture_decision_records.md` includes:

```text
ADR-001 target migration platform
ADR-002 four-phase migration execution model
ADR-003 redesign legacy workloads instead of direct translation
ADR-004 preserve parser, datatype, and lineage contracts
ADR-005 govern customer-level and financial data
ADR-006 validation gates before consumer cutover
```

Adapter implication:

```text
adrs_ref -> architecture_decision_records.md
```

Quality note:

```text
The sample ADR has placeholder text like "target platform" in some places.
Agent 4 integration should not fail solely because narrative content has placeholders, but macro_review_gateway should expose ADRs for human review.
```

## State Refs Agent 4 Wants To Update

Agent 4 README lists:

```text
adrs_ref
migration_plan_ref
build_spec_ref
architecture_diagram_ref
diagram_ref
final_artifacts_ref
```

Current orchestrator expected Agent 4-owned refs are:

```text
adrs_ref
architecture_diagram_ref
diagram_ref
migration_plan_ref
build_spec_ref
```

Potential conflict:

```text
final_artifacts_ref is currently treated as Agent 5-owned in the orchestrator ownership model.
```

Before final integration, decide one of these:

```text
Option A: Keep final_artifacts_ref Agent 5-owned. Agent 4 final_artifacts_manifest.json is referenced indirectly through build_spec_ref or migration_plan_ref.
Option B: Allow Agent 4 to write final_artifacts_ref as an architecture package manifest, and adjust artifact ownership/tests.
```

Conservative first choice:

```text
Do not let Agent 4 update final_artifacts_ref until ownership is explicitly changed.
```

## Orchestrator-Specific Integration Risks

### 1. Workspace Path Double Run ID

Agent 4 README says it writes under:

```text
{workspace_path}/{run_id}/output/docs
```

But orchestrator state already uses:

```text
state.workspace_path = workspace/{run_id}
```

So a naive adapter may accidentally create:

```text
workspace/{run_id}/{run_id}/output/docs
```

Adapter must normalize this so Agent 4 writes under:

```text
workspace/{run_id}/output/docs/...
workspace/{run_id}/state/agent_4_checkpoint.sqlite
```

### 2. Protected State Mutation

Agent 4 README says that after successful global-state update, the run is set back to `GENERATING` and `entry_agent` is set to `AGENT_5`.

In the high-level orchestrator, these are protected fields:

```text
status
entry_agent
gates
errors
pipeline_run_history
hitl_log
workspace_path
target_config
trace_context
```

Agent 4 adapter must not allow the Agent 4 package to mutate protected orchestrator fields directly. The orchestrator wrapper and router own status, history, gate state, and next-node routing.

### 3. Internal HITL Vs Orchestrator HITL

Agent 4 has its own internal `hitl_review` node.

The high-level orchestrator already has:

```text
agent_4 -> macro_review_gateway(review_phase=ARCHITECTURE)
```

Preferred integration direction:

```text
Use Agent 4 in external-HITL-compatible mode.
Use hitl_mode="interrupt_payload" or interrupt_before=["hitl_review"].
Let the high-level orchestrator macro_review_gateway own human approval/rework.
```

Avoid creating two independent human review systems for the same architecture phase.

### 4. JSON Refs From Agent 2

Agent 4 requires structured JSON inputs. If current Agent 2 refs point to Markdown:

```text
technical_spec_ref -> technical_spec_vN.md
functional_spec_ref -> functional_spec_vN.md
```

then adapter must locate equivalent JSON artifacts, for example:

```text
technical_spec_vN.json
functional_spec_vN.json
metadata_sidecar.json
```

Do not pass `.md` files into Agent 4 JSON loaders.

### 5. Agent 5 Routing Readiness

Agent 4 README says route to Agent 5 only after final refs exist in `MMISGlobalState.output_paths` or corresponding final ref fields.

In the current orchestrator, Agent 4 should complete with required Agent 4 refs populated, then the high-level graph opens:

```text
macro_review_gateway(review_phase=ARCHITECTURE)
```

After human approval, routing goes to:

```text
agent_5
```

Agent 5 should consume:

```text
build_spec_ref
migration_plan_ref
architecture_diagram_ref
diagram_ref
adrs_ref
```

## Preferred Agent 4 Adapter Contract

Add or adapt:

```text
app/Agents/architecture_agent/agent.py
```

Expose:

```python
def run(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

or async if needed:

```python
async def run(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

Adapter responsibilities:

```text
1. Validate required upstream refs exist.
2. Resolve JSON refs for Agent 2 specs.
3. Normalize workspace path to avoid workspace/{run_id}/{run_id}.
4. Build Agent 4 internal state with build_initial_agent4_state(global_state).
5. Configure SQLite checkpointer under workspace/{run_id}/state/agent_4_checkpoint.sqlite.
6. Invoke Agent 4 graph in external-HITL-compatible mode.
7. Map Agent 4 produced final/draft artifacts back to MMISGlobalState refs.
8. Update only Agent 4-owned artifact refs.
9. Preserve orchestrator protected fields.
10. Raise exceptions for technical failures instead of mutating status/errors directly.
```

## Expected Final Agent 4 Orchestrator Contract

Reads:

```text
state.run_id
state.workspace_path
state.analysis_report_ref
state.technical_spec_ref
state.functional_spec_ref
state.tech_function_spec_ref optional fallback
state.metadata_sidecar_ref optional
state.future_state_brief_ref
state.manifest_ref optional
state.target_config optional
state.trace_context optional
state.human_reviewer_pool optional
state.thread_id optional
state.rework_instruction optional
state.open_questions optional
```

Writes files under:

```text
workspace/{run_id}/output/docs/...
workspace/{run_id}/state/agent_4_checkpoint.sqlite
```

Updates only:

```text
adrs_ref
architecture_diagram_ref
diagram_ref
migration_plan_ref
build_spec_ref
```

Does not mutate:

```text
status
entry_agent
stop_after_agent
gates
errors
pipeline_run_history
hitl_log
workspace_path
target_config
trace_context
```

Routes after completion:

```text
agent_4 -> macro_review_gateway(review_phase=ARCHITECTURE)
```

Routes after Macro Review approval:

```text
macro_review_gateway(ARCHITECTURE APPROVE) -> agent_5
```

## Docker / Resource Note

Current observed Docker memory usage before Agent 4 integration:

```text
mmis-api       about 344 MiB
mmis-phoenix   about 378 MiB
total visible container memory about 722 MiB
```

Command used:

```powershell
docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.CPUPerc}}"
```

Recheck after Agent 4 integration because Agent 4 graph/checkpoint/LLM dependencies may increase memory usage.

## Pre-Pull Checklist

Before pulling Agent 4 code into `integration/agent4-orchestrator`:

```text
1. Confirm Agent 4 branch name.
2. Confirm actual package path is app/Agents/architecture_agent.
3. Confirm if Agent 4 exposes an adapter already.
4. Confirm whether dependencies are already in requirements.txt.
5. Confirm whether Agent 4 can run deterministic/no-LLM in Docker for tests.
6. Confirm how to bypass or externalize internal HITL.
7. Confirm JSON artifacts expected from Agent 2.
```

## Post-Pull Checklist

After pulling Agent 4 code:

```text
1. Inspect package tree and imports.
2. Inspect graph/state/checkpointing APIs against README.
3. Add/patch adapter run(state).
4. Wire orchestrator agent_4_node to real adapter.
5. Update artifact ownership only if final_artifacts_ref ownership is explicitly changed.
6. Add tests for Agent 4 adapter contract.
7. Add tests for macro_review_gateway ARCHITECTURE routing.
8. Run Docker validation.
9. Manually test Agent 1 -> Agent 2 -> Human Gateway -> Agent 3 -> Macro Review FUTURE_STATE -> Agent 4 -> Macro Review ARCHITECTURE.
```

## Current Decision

Agent 4 is ready for integration planning, but code should be pulled only after confirming the branch and resolving the adapter decisions above.
## Current Agent 4 Internal HITL Implementation

Status after latest integration work:

```text
Agent 4 internal HITL is no longer auto-approved by the orchestrator adapter.
```

Current runtime shape:

```text
agent_4 draft generation
-> persist_review_package
-> pause before Agent 4 hitl_review
-> orchestrator opens agent_4_review gate
-> frontend/user reviews draft artifacts through /pipeline/{run_id}/hitl/current
-> user submits /pipeline/{run_id}/hitl/agent_4_review/decision
```

If `agent_4_review` is approved:

```text
/pipeline/{run_id}/resume
-> agent_4 resumes from workspace/{run_id}/state/agent_4_checkpoint.sqlite
-> Agent 4 hitl_review receives approved resume payload
-> generate_build_spec
-> persist_final_artifacts
-> update Agent 4-owned refs only
-> macro_review_gateway(review_phase=ARCHITECTURE)
```

If `agent_4_review` requests rework with `feedback_impact=ARCHITECTURE`:

```text
/pipeline/{run_id}/resume
-> agent_4 resumes from checkpoint with rejected resume payload
-> prepare_regeneration
-> regenerate_selected_sections
-> persist a new draft review package
-> opens agent_4_review again
```

If `agent_4_review` requests rework with upstream impact:

```text
SOURCE_ANALYSIS -> agent_1
DOCUMENTATION -> agent_2
FUTURE_STATE -> agent_3
ARCHITECTURE -> agent_4
```

Agent 4 internal review artifacts exposed to frontend:

```text
migration_plan_draft.md
review_manifest.json
agent_4_checkpoint.sqlite reference for resume continuity
```

This means there are two architecture controls now:

```text
agent_4_review: internal Agent 4 draft review before final architecture artifacts/build spec are produced.
macro_review_gateway(ARCHITECTURE): high-level cross-agent architecture approval before Agent 5.
```
