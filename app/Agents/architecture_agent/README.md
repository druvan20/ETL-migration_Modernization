# Architecture Agent - Agent 4

Agent 4 creates the migration architecture package for the ETL Migration Intelligence System. It reads upstream JSON artifacts from earlier agents, normalizes them into a canonical input contract, generates a migration plan, sends the plan through human review, and publishes final artifacts for Agent 5 after approval.

This README is written for engineers attaching Agent 4 to the high-level orchestrator.

## Position In The System

```mermaid
flowchart LR
    ORCH["High-Level Orchestrator"] --> A4["Agent 4: Architecture Agent"]
    A4 --> ORCH
    ORCH <--> STATE["MMISGlobalState / MigrationContext"]
    A4 --> CHECKPOINTS["SQLite Checkpoints"]
    A4 --> ARTIFACTS["Workspace Artifact Storage"]
    A4 --> HITL["Human Review"]
    HITL --> A4
    A4 --> A5["Agent 5 Handoff"]
```

Agent 4 should be called by the high-level orchestrator. It should not call Agent 1, Agent 2, Agent 3, or Agent 5 directly. The orchestrator is responsible for passing artifact references through `MMISGlobalState` and routing the run to Agent 5 only after Agent 4 publishes approved final refs.

## Main Entry Points

- `run_agent4_local.py`: local CLI runner used for Docker and manual validation.
- `graph.py`: LangGraph workflow definition.
- `state.py`: Agent 4 state contract and initial state builder.
- `nodes/`: graph nodes for loading inputs, generation, review, regeneration, final persistence, and global-state update.
- `tools/`: shared validation, artifact IO, checkpointing, upstream normalization, manifest derivation, LLM, and Mermaid helpers.
- `prompts/`: prompts used by LLM-backed generation nodes.
- `templates/migration_plan.md.j2`: final draft plan assembly template.

For orchestrator integration, the most important functions are:

```python
from app.Agents.architecture_agent.graph import build_graph
from app.Agents.architecture_agent.state import build_initial_agent4_state
from app.Agents.architecture_agent.tools.checkpointing import (
    default_checkpoint_path,
    open_sqlite_checkpointer,
)
```

## Required Inputs

Agent 4 expects upstream artifact refs in `MMISGlobalState`.

Required:

- `run_id`
- `workspace_path`
- `analysis_report_ref`: Agent 1 JSON analysis report
- `future_state_brief_ref`: Agent 3 JSON future-state brief
- Either:
  - `technical_spec_ref` and `functional_spec_ref`: Agent 2 JSON artifacts, preferred
  - `tech_function_spec_ref`: combined Agent 2 JSON fallback

Optional:

- `manifest_ref`: JSON manifest. If missing, Agent 4 can derive one from the analysis report.
- `target_config`
- `trace_context`
- `human_reviewer_pool`
- `thread_id`

Important: Agent 4 reads JSON input artifacts only. Do not pass Markdown files as upstream refs. Markdown specs are useful for humans, but the agent code expects structured JSON for validation, normalization, and traceable handoff.

## Output Locations

Agent 4 writes artifacts under:

```text
{workspace_path}/{run_id}/output/docs
```

SQLite checkpoints are written under:

```text
{workspace_path}/{run_id}/state/agent_4_checkpoint.sqlite
```

The local filesystem acts as the artifact store for local and Docker runs. In a deployed orchestrator, these paths can map to blob storage refs as long as `read_artifact` and `write_artifact` can resolve them.

## Draft And Intermediate Artifacts

Before HITL approval, Agent 4 writes draft and supporting artifacts in `output/docs`.

Common files:

- `canonical_upstream_inputs.json`
- `manifest.json` when manifest is derived
- `migration_blueprint.json`
- `phased_plan_fragment.md`
- `env_topology_fragment.md`
- `implementation_readiness_fragment.md`
- `diagrams_fragment.json`
- `safety_fragment.md`
- `architecture_reasoning.md`
- `migration_plan_draft_iter_XX.md`
- `review_manifest_iter_XX.json`
- `migration_plan_draft.md`
- `review_manifest.json`

The iteration-specific files preserve review history. The non-iteration filenames are latest aliases for easy review.

## Final Approved Artifacts

After HITL approval, final artifacts are written under:

```text
{workspace_path}/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/final
```

Final files:

- `migration_blueprint.json`
- `architecture_decision_records.md`
- `migration_plan.md`
- `build_spec.json`
- `architecture_diagram.mmd`
- `diagrams.json`
- `final_artifacts_manifest.json`

Agent 4 then updates these `MMISGlobalState` refs:

- `adrs_ref`
- `migration_plan_ref`
- `build_spec_ref`
- `architecture_diagram_ref`
- `diagram_ref`
- `final_artifacts_ref`

After successful global-state update, the run is set back to `GENERATING` and `entry_agent` is set to `AGENT_5`.

## Runtime Flow

```mermaid
flowchart TD
    START([Start]) --> LOAD["load_inputs"]
    LOAD --> BLUEPRINT["generate_blueprint"]
    BLUEPRINT --> PHASED["generate_phased_plan"]
    PHASED --> ENV["generate_env_topology"]
    ENV --> READY["generate_implementation_readiness"]
    READY --> DIAGRAMS["generate_diagrams"]
    DIAGRAMS --> SAFETY["generate_safety"]
    SAFETY --> REASON["generate_architecture_reasoning"]
    REASON --> ASSEMBLE["assemble_plan"]
    ASSEMBLE --> CRITIQUE["critique_review"]
    CRITIQUE -->|approved| PACKAGE["persist_review_package"]
    CRITIQUE -->|rejected| REGEN["regenerate_selected_sections"]
    REGEN --> CRITIQUE
    PACKAGE --> HITL["hitl_review"]
    HITL -->|approved| BUILD["generate_build_spec"]
    HITL -->|rejected| PREP["prepare_regeneration"]
    HITL -->|paused| END([End])
    PREP --> REGEN
    BUILD --> FINAL["persist_final_artifacts"]
    FINAL --> UPDATE["update_global_state"]
    UPDATE --> END
```

## HITL Behavior

Agent 4 has an internal human-review gate after the draft plan is created and deterministic critique has passed.

Supported HITL modes:

- `local_cli`: prompts in the terminal for reviewer name, approval/rejection, comments, and affected sections.
- `interrupt_payload`: returns a structured payload for an external UI or high-level orchestrator to present to a reviewer.

The default maximum human review rejections is `3`. On rejection, Agent 4 regenerates only the selected affected sections:

- `phased_plan`
- `env_topology`
- `implementation_readiness`
- `diagrams`
- `safety`

When HITL is approved, Agent 4 generates the Agent 5 build spec and persists final approved artifacts.

## Checkpoint And Resume

The local runner uses a LangGraph SQLite checkpointer by default. This allows Agent 4 to pause before human review and resume later with the same `run_id` and `thread_id`.

Default checkpoint path:

```text
{workspace_path}/{run_id}/state/agent_4_checkpoint.sqlite
```

Useful CLI flags:

- `--pause-before-hitl`: checkpoint and stop before the HITL node.
- `--resume`: resume the same `run_id` from the SQLite checkpoint.
- `--disable-checkpoint`: run without SQLite checkpointing.
- `--skip-hitl`: stop after pre-HITL critique and draft package persistence.
- `--hitl-mode interrupt_payload`: return structured review payload instead of local terminal prompt.

Do not use `--resume` or `--pause-before-hitl` with `--disable-checkpoint`.

## Docker Run Example

Interactive HITL and LLM enabled:

```powershell
docker run --rm -it `
  --env-file .env `
  --entrypoint python `
  -v "C:\Users\sjoshi15\HU_SPARK\Product Month\ETL_Migration_Intelligence_System:/app" `
  -w /app `
  etl-migration:latest `
  -m app.Agents.architecture_agent.run_agent4_local `
  --run-id input2_agent4_llm_hitl_check `
  --workspace-path workspace `
  --manifest-ref workspace/input2/manifest.json `
  --analysis-report-ref "workspace/input2/legacy_analysis_report 3.json" `
  --technical-spec-ref workspace/input2/technical_spec_v3.json `
  --functional-spec-ref workspace/input2/functional_spec_v3.json `
  --future-state-brief-ref workspace/input2/my_rag_run_future_state_brief.json `
  --hitl-mode local_cli `
  --log-level INFO
```

Pause before HITL so an orchestrator can pick up review:

```powershell
docker run --rm -it `
  --env-file .env `
  --entrypoint python `
  -v "C:\Users\sjoshi15\HU_SPARK\Product Month\ETL_Migration_Intelligence_System:/app" `
  -w /app `
  etl-migration:latest `
  -m app.Agents.architecture_agent.run_agent4_local `
  --run-id input2_agent4_pause `
  --workspace-path workspace `
  --manifest-ref workspace/input2/manifest.json `
  --analysis-report-ref "workspace/input2/legacy_analysis_report 3.json" `
  --technical-spec-ref workspace/input2/technical_spec_v3.json `
  --functional-spec-ref workspace/input2/functional_spec_v3.json `
  --future-state-brief-ref workspace/input2/my_rag_run_future_state_brief.json `
  --pause-before-hitl `
  --hitl-mode interrupt_payload `
  --log-level INFO
```

Resume after checkpoint:

```powershell
docker run --rm -it `
  --env-file .env `
  --entrypoint python `
  -v "C:\Users\sjoshi15\HU_SPARK\Product Month\ETL_Migration_Intelligence_System:/app" `
  -w /app `
  etl-migration:latest `
  -m app.Agents.architecture_agent.run_agent4_local `
  --run-id input2_agent4_pause `
  --workspace-path workspace `
  --resume `
  --log-level INFO
```

## Orchestrator Integration Checklist

1. Build `MMISGlobalState` with all upstream JSON refs.
2. Call `build_initial_agent4_state(global_state)`.
3. Create a checkpointer with `default_checkpoint_path` and `open_sqlite_checkpointer`.
4. Build the graph with `build_graph(run_id, checkpointer=checkpointer, ...)`.
5. Invoke the graph with `thread_id` in LangGraph config.
6. If using external HITL, pause before `hitl_review` or use `hitl_mode="interrupt_payload"`.
7. On approval, let Agent 4 continue through `generate_build_spec`, `persist_final_artifacts`, and `update_global_state`.
8. Route to Agent 5 only after final refs exist in `MMISGlobalState.output_paths` or the corresponding final ref fields.

Minimal Python shape:

```python
from app.Agents.architecture_agent.graph import build_graph
from app.Agents.architecture_agent.state import build_initial_agent4_state
from app.Agents.architecture_agent.tools.checkpointing import (
    default_checkpoint_path,
    open_sqlite_checkpointer,
)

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

## Important Contracts

- Input refs must be JSON.
- Manifest job IDs and pipeline IDs are identity fields. Do not let LLM output rename them.
- `canonical_upstream_inputs.json` is the preferred internal evidence source for generation.
- Build spec `implementation_units[*].source_jobs` must match blueprint assignments and manifest jobs.
- Known source-backed values should be preserved. Use `HITL_REQUIRED` only for decisions that truly need human judgment.
- Final artifacts are persisted only after `hitl_decision == "approved"`.
- Agent 5 should consume `build_spec.json`, `migration_plan.md`, `migration_blueprint.json`, diagrams, and ADR refs from final artifacts only.

## Validation Commands

Run focused tests:

```powershell
python -m unittest app.Agents.architecture_agent.tests.test_remediation_p0
```

Compile the package:

```powershell
python -m compileall app\Agents\architecture_agent
```

Check an output folder:

```powershell
python -c "from app.Agents.architecture_agent.tools.output_quality_checks import run_output_quality_checks; failures = run_output_quality_checks(r'workspace\input2_agent4_llm_hitl_check\output\docs'); print('\n'.join(failures) if failures else 'OK')"
```

## Common Failure Modes

- Passing `.md` upstream refs instead of `.json` refs.
- Missing Agent 2 structured spec refs.
- HITL rejection count exceeding the maximum review iterations.
- A build spec unit referencing a source job that is not assigned in the blueprint.
- LLM output dropping exact source IDs, schema refs, business rule IDs, or transformation step IDs.
- Missing `architecture_overview` diagram before final artifact persistence.
- Running `--resume` with a different `run_id`, `thread_id`, or checkpoint path.

## Development Notes

When changing Agent 4, keep deterministic validation around source identity and artifact refs. LLM generation can enrich text, rationale, diagrams, and implementation guidance, but the deterministic seed and validators should continue to protect source job coverage, pipeline IDs, schema refs, transformation lineage, and Agent 5 handoff shape.

Add tests when changing:

- input normalization
- manifest derivation
- blueprint/build-spec validation
- HITL routing or rejection behavior
- final artifact refs
- global-state update behavior
