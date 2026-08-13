# Agent 4: Architecture Agent Implementation Guide

**Target implementer:** Coding Agent  
**Framework:** LangGraph (Python)  
**Component:** Multi-Agent Migration Intelligence System (MMIS)  
**Current repo location:** `app/Agents/architecture_agent/`

## 1. Scope

This guide defines the implementation plan for Agent 4, the Architecture Agent.

It covers:

- LangGraph node inventory with input/output contracts
- Tool inventory with signatures and responsibilities
- Checkpointer configuration
- HITL (Human-in-the-Loop) review flow
- Complete LangGraph state flow
- File layout mapped to the current repository

Implementation must be deterministic where possible, especially for template assembly, file I/O, validation, persistence, and routing. LLM calls should be used only where reasoning is required:

- Migration blueprint
- Phased migration plan
- Environment topology
- Mermaid diagrams
- Safety and rollback guidance
- Agent 5 build specification

The corrected HITL architecture is:

- Human review happens on a persisted draft, not an in-memory artifact.
- Reviewer comments are fed back into regeneration.
- Multiple rejected sections can be regenerated in one review cycle.
- Draft persistence and final persistence are separated.
- Review loops are bounded, auditable, and resume-safe.

## 2. Current Project Layout

The current repository structure is the source of truth. Agent 4 should be implemented under `app/Agents/architecture_agent/`.

```text
app/
`-- Agents/
    `-- architecture_agent/
        |-- __init__.py
        |-- agent4.md
        |-- agent4.txt
        |-- graph.py
        |-- state.py
        |-- nodes/
        |   |-- __init__.py
        |   |-- load_inputs.py
        |   |-- generate_blueprint.py
        |   |-- generate_phased_plan.py
        |   |-- generate_env_topology.py
        |   |-- generate_diagrams.py
        |   |-- generate_safety.py
        |   |-- assemble_plan.py
        |   |-- persist_review_package.py
        |   |-- hitl_review.py
        |   |-- route_after_hitl.py
        |   |-- prepare_regeneration.py
        |   |-- generate_build_spec.py
        |   |-- persist_final_artifacts.py
        |   `-- update_global_state.py
        |-- tools/
        |   |-- __init__.py
        |   |-- fs_tools.py
        |   |-- llm_client.py
        |   |-- mermaid_validator.py
        |   |-- json_validator.py
        |   `-- template_renderer.py
        |-- prompts/
        |   |-- blueprint.md
        |   |-- phased_plan.md
        |   |-- env_topology.md
        |   |-- diagrams.md
        |   |-- safety.md
        |   `-- build_spec.md
        `-- templates/
            `-- migration_plan.md.j2
```

## 3. Mapping To Current Repo

Earlier drafts may refer to `mmis/agents/agent_4_architecture/`. Do not use that path in this repo.

| Architecture concept | Current repo location |
| --- | --- |
| Agent 4 package | `app/Agents/architecture_agent/` |
| Agent 4 graph wiring | `app/Agents/architecture_agent/graph.py` |
| Agent 4 local state | `app/Agents/architecture_agent/state.py` |
| Agent 4 nodes | `app/Agents/architecture_agent/nodes/` |
| Agent 4 tools | `app/Agents/architecture_agent/tools/` |
| Agent 4 prompts | `app/Agents/architecture_agent/prompts/` |
| Agent 4 templates | `app/Agents/architecture_agent/templates/` |
| Global orchestrator state | `app/mmis_global_state.py` |
| Shared observability helpers | `app/observability/tracing.py` |

## 4. Global State Contract

Agent 4 must comply with the current `MMISGlobalState` model in `app/mmis_global_state.py`.

### 4.1 Global Fields Read By Agent 4

Agent 4 reads these global fields:

```text
run_id
thread_id
workspace_path
target_config
trace_context
manifest_ref
analysis_report_ref
technical_spec_ref
functional_spec_ref
tech_function_spec_ref
future_state_brief_ref
human_reviewer_pool
gates
hitl_log
pipeline_run_history
errors
```

Notes:

- `manifest_ref` is preferred as the authoritative scope contract. If it is
  missing or points to an unavailable file, `load_inputs` derives
  `manifest.json` from `analysis_report_ref`, writes it to the run artifact
  directory, and updates `manifest_ref` in Agent 4 state and the copied
  `MMISGlobalState`.
- `technical_spec_ref` and `functional_spec_ref` are the preferred Agent 2 inputs.
- `tech_function_spec_ref` is a temporary compatibility field for older combined Agent 2 output. Use it only as a fallback when the split refs are not present.
- `workspace_path` should drive the Agent 4 artifact directory. If it is missing, use `./workspace/mmis_runs/{run_id}/agent_4`.
- `target_config` and `trace_context` are already dictionaries in global state and should be copied into `Agent4State`.

### 4.2 Global Fields Written By Agent 4

Agent 4 writes only final approved artifact references back to global state:

```text
migration_plan_ref
build_spec_ref
architecture_diagram_ref
diagram_ref
final_artifacts_ref
status
gates
hitl_log
pipeline_run_history
errors
```

Rules:

- `migration_plan_ref` points to the approved final migration plan.
- `build_spec_ref` points to the approved Agent 5 handoff build specification.
- `architecture_diagram_ref` should point to the primary architecture diagram artifact when available.
- `diagram_ref` can point to the full diagrams artifact when multiple Mermaid diagrams are persisted together.
- `final_artifacts_ref` should point to a manifest that lists all final Agent 4 outputs, including blueprint, migration plan, diagrams, and build spec.
- Draft review paths must not be written to final artifact refs.
- HITL gate state belongs in `gates` using `GateRecord`.
- Human review actions belong in `hitl_log` using `HITLLogEntry`.
- Agent execution audit records belong in `pipeline_run_history` using `PipelineRunEvent`.
- Failures should be captured in `errors` using `ErrorRecord`.

## 5. State Definition

`Agent4State` is the LangGraph-internal working state. It is distinct from `MMISGlobalState`, which is the orchestrator-level state defined in `app/mmis_global_state.py`.

At the end of the run, Agent 4 writes selected final artifact references back to `MMISGlobalState`.

### 5.1 Inputs

Populated by `load_inputs`:

```text
run_id: str
artifact_dir: str
future_state_brief: dict
technical_spec: dict
functional_spec: dict
tech_function_spec: dict | None
analysis_report: dict
manifest: dict
target_config: dict
trace_context: dict
```

### 5.2 Generated State

```text
blueprint: dict
blueprint_path: str
phased_plan_body_md: str
env_topology_md: str
diagrams_mermaid: dict
safety_md: str
migration_plan_md: str
build_spec: dict
```

### 5.3 Review State

```text
gate_id: str
draft_plan_path: str
draft_review_manifest_path: str
hitl_decision: str
hitl_reviewer: str | None
hitl_comments: str | None
hitl_affected_sections: list[str] | None
section_feedback: dict
sections_to_regenerate: list[str]
review_iteration: int
max_review_iterations: int
review_history: list[dict]
```

### 5.4 Final Artifact State

```text
output_paths: dict
```

Notes:

- `review_iteration` starts at `0`.
- `max_review_iterations` defaults to `3` unless overridden by the orchestrator.
- `section_feedback` maps section keys to reviewer guidance.
- `review_history` stores every review decision for auditability and debugging.
- `output_paths` contains final approved artifact references only.
- Draft paths are kept separately and must not be written back as final output references.
- `output_paths` keys must map cleanly to fields that exist in `MMISGlobalState`.

## 6. LangGraph Node Inventory

Each node is a pure function from `Agent4State` to a partial or full state update, except explicit side-effect nodes that persist files or update global state.

| # | Node | Type | LLM? | Inputs | Outputs |
| --- | --- | --- | --- | --- | --- |
| 1 | `load_inputs` | Sequential | No | `run_id`, `trace_context` | Input artifacts, review defaults |
| 2 | `generate_blueprint` | Sequential | Yes | Loaded inputs | `blueprint`, `blueprint_path` |
| 3a | `generate_phased_plan` | Parallel | Yes | `blueprint`, `future_state_brief`, `technical_spec`, `functional_spec`, `tech_function_spec`, `section_feedback` | `phased_plan_body_md` |
| 3b | `generate_env_topology` | Parallel | Yes | `blueprint`, `future_state_brief`, `target_config`, `section_feedback` | `env_topology_md` |
| 3c | `generate_diagrams` | Parallel | Yes | `blueprint`, `section_feedback` | `diagrams_mermaid` |
| 4 | `generate_safety` | Sequential | Yes | `blueprint`, `phased_plan_body_md`, `future_state_brief`, `section_feedback` | `safety_md` |
| 5 | `assemble_plan` | Sequential | No | Plan fragments, diagrams, blueprint | `migration_plan_md` |
| 6 | `persist_review_package` | Sequential | No | `migration_plan_md`, `run_id`, `artifact_dir`, `review_iteration` | `draft_plan_path`, `draft_review_manifest_path` |
| 7 | `hitl_review` | Interrupt | No | Draft paths and review payload | `hitl_decision`, `hitl_comments`, `hitl_affected_sections` |
| 8 | `route_after_hitl` | Router | No | `hitl_decision` | `approved` or `rejected` |
| 9 | `prepare_regeneration` | Sequential | No | HITL rejection payload | `sections_to_regenerate`, `section_feedback`, `review_iteration`, `review_history` |
| 10 | `generate_build_spec` | Sequential | Yes | `blueprint`, `migration_plan_md`, `technical_spec`, `functional_spec`, `tech_function_spec` | `build_spec` |
| 11 | `persist_final_artifacts` | Sequential | No | Final approved artifacts | `output_paths` |
| 12 | `update_global_state` | Sequential | No | `output_paths`, review/audit metadata | Updated `MMISGlobalState` references |

## 7. Node Contracts

### 7.1 `load_inputs`

Responsibilities:

- Read `MMISGlobalState` references from orchestrator-injected fields.
- Open and parse all upstream artifact files.
- Use `manifest_ref` when available, or derive a bootstrap manifest from
  `analysis_report_ref` when the manifest is missing or unavailable.
- Fail fast with explicit path context if a required non-derivable artifact is missing.
- Resolve Agent 2 inputs from `technical_spec_ref` and `functional_spec_ref`.
- Fall back to `tech_function_spec_ref` only when the split Agent 2 refs are absent.
- Derive `artifact_dir` from `workspace_path` when available.
- Initialize review controls:
  - `review_iteration = 0`
  - `max_review_iterations = 3`
  - `review_history = []`
  - `section_feedback = {}`
  - `sections_to_regenerate = []`

### 7.2 `generate_blueprint`

Responsibilities:

- Hard-code the 4-phase structure.
- Assign each job in manifest pipelines to exactly one of `P1` through `P4`.
- Validate structured JSON with `validate_blueprint`.
- Retry up to 3 times on schema failure.
- Persist the blueprint artifact immediately.

Rules:

- Use temperature `0`.
- Do not let the LLM invent phases.
- Do not mutate upstream artifacts.
- Keep phase taxonomy deterministic.

### 7.3 `generate_phased_plan`

Responsibilities:

- Generate per-phase, per-pipeline detail for `P1` through `P4`.
- Apply `future_state_brief` redesign patterns to Phase 2.
- Use `technical_spec` and `functional_spec` as the preferred planning inputs.
- Use `tech_function_spec` only as a compatibility fallback.
- Return one Markdown fragment.
- Incorporate `section_feedback["phased_plan"]` when present.

Rules:

- On regeneration, use reviewer comments as hard constraints.
- Do not modify unrelated sections.

### 7.4 `generate_env_topology`

Responsibilities:

- Cover project structure, IAM, VPC, and data governance tagging.
- Apply scalability constraints and volume-to-tier mapping.
- Incorporate `section_feedback["env_topology"]` when present.

Rules:

- Preserve prior context unless feedback requires change.
- Return a single Markdown fragment.

### 7.5 `generate_diagrams`

Responsibilities:

- Produce one high-level diagram and one per-phase diagram, for five diagrams total.
- Validate each diagram with `validate_mermaid`.
- Incorporate `section_feedback["diagrams"]` when present.

Rules:

- Diagram keys must remain stable across reruns.
- Reject malformed Mermaid and retry up to 3 times.

### 7.6 `generate_safety`

Responsibilities:

- For each phase, produce rollback procedures and validation checkpoints.
- Prioritize top risks from `future_state_brief`.
- Incorporate `section_feedback["safety"]` when present.

Rules:

- Regenerate only when explicitly requested or when phased plan changes require refreshed safety content.

### 7.7 `assemble_plan`

Responsibilities:

- Render with Jinja2 using `migration_plan.md.j2`.
- Inline diagrams into relevant sections.
- Build a complete draft migration plan.

Rules:

- No file writes.
- No LLM calls.
- Deterministic assembly only.

### 7.8 `persist_review_package`

Responsibilities:

- Write the draft migration plan to a reviewable location before HITL.
- Optionally write a lightweight review manifest.
- Return `draft_plan_path` and `draft_review_manifest_path`.

Rules:

- This is draft persistence, not final persistence.
- File naming must distinguish draft from final.
- Writes must be atomic.

### 7.9 `hitl_review`

Responsibilities:

- Interrupt execution with a review payload.
- Present reviewer with draft artifact references.
- Create or update a `GateRecord` in global `gates` for the Agent 4 review gate.

Rules:

- Must not depend on `output_paths`.
- If decision is `rejected`, comments and affected sections are required.
- Allowed affected section keys are `phased_plan`, `env_topology`, `diagrams`, and `safety`.
- Review decisions must be auditable through `HITLLogEntry`.

### 7.10 `route_after_hitl`

Responsibilities:

- Return `approved` or `rejected`.
- Fail fast on invalid decision values.

Rules:

- Keep routing simple.
- Section-level branching is handled by `prepare_regeneration`.

### 7.11 `prepare_regeneration`

Responsibilities:

- Validate rejection payload.
- Increment `review_iteration`.
- Enforce `max_review_iterations`.
- Normalize `hitl_affected_sections` into `sections_to_regenerate`.
- Map reviewer comments into `section_feedback`.
- Append an entry to `review_history`.
- Update the matching `GateRecord` with rejection status/details.
- Append a `HITLLogEntry` with reviewer, decision, target agent, and notes.

Rules:

- Raise an explicit error if `review_iteration` exceeds `max_review_iterations`.

### 7.12 `generate_build_spec`

Responsibilities:

- Generate structured JSON per the Agent 5 handoff schema.
- Use `technical_spec` and `functional_spec` as preferred inputs.
- Use `tech_function_spec` only as a compatibility fallback.
- Validate output with `validate_build_spec`.
- Retry up to 3 times.

Rules:

- Use temperature `0`.
- Run only after approval.

### 7.13 `persist_final_artifacts`

Responsibilities:

- Persist approved final artifacts.
- Return stable final output paths.
- Recommended outputs:
  - `migration_plan_ref`
  - `build_spec_ref`
  - `architecture_diagram_ref`
  - `diagram_ref`
  - `final_artifacts_ref`

Rules:

- Use atomic writes only.
- Make persistence replay-safe on retries and resume.
- The blueprint path should be included inside the final artifacts manifest referenced by `final_artifacts_ref`.

### 7.14 `update_global_state`

Responsibilities:

- Mutate `MMISGlobalState`.
- Write only final approved references.
- Set or preserve these refs according to `output_paths`:
  - `migration_plan_ref`
  - `build_spec_ref`
  - `architecture_diagram_ref`
  - `diagram_ref`
  - `final_artifacts_ref`
- Append `PipelineRunEvent` audit entries for Agent 4 execution.
- Append `ErrorRecord` entries for recoverable or terminal failures.
- Set `status` according to orchestrator policy, for example `PLANNING`, `PENDING_REVIEW`, `BLOCKED`, `FAILED`, or `COMPLETED`.

Rules:

- Do not write draft references.
- Must be idempotent.

## 8. Tool Inventory

Tools are utility modules used by nodes, not tool-calling agents exposed to the LLM.

| Tool | Module | Purpose |
| --- | --- | --- |
| `read_artifact(path)` | `tools/fs_tools.py` | Read and parse JSON or Markdown artifacts. |
| `write_artifact(path, content)` | `tools/fs_tools.py` | Write artifacts atomically. |
| `ensure_dir(path)` | `tools/fs_tools.py` | Create artifact directories when missing. |
| `invoke_llm(prompt, schema=None)` | `tools/llm_client.py` | Shared LLM wrapper with retry, tracing, and optional schema validation. |
| `validate_mermaid(diagram_str)` | `tools/mermaid_validator.py` | Parse-check Mermaid and raise on syntax error. |
| `validate_blueprint(obj)` | `tools/json_validator.py` | JSON Schema validation for migration blueprint. |
| `validate_build_spec(obj)` | `tools/json_validator.py` | JSON Schema validation for build spec. |
| `render_migration_plan(context)` | `tools/template_renderer.py` | Jinja2 render of migration plan template. |

Tool expectations:

- `fs_tools.py`: Draft and final artifacts must use distinct names. Read failures must include path context.
- `llm_client.py`: Return `dict` when a schema is provided and `str` otherwise. Propagate `trace_context`.
- `json_validator.py`: Schemas should be versioned and validation errors should be readable.
- `mermaid_validator.py`: Validate each diagram independently and report the failed diagram key.

## 9. Checkpointer

LangGraph requires a checkpointer for HITL interrupts and reliable resume. Agent 4 uses SQLite for local development; production can swap to Postgres.

Build graph contract:

```python
build_graph(run_id, checkpointer=None, global_state_updater=None)
```

Default local checkpointer path:

```text
./workspace/mmis_runs/{run_id}/agent_4/checkpoint.sqlite
```

Checkpointer responsibilities:

- Persist state at every node boundary.
- Enable resume after `hitl_review`.
- Support crash recovery.
- Preserve branch state so only affected sections rerun.

Thread ID convention:

```text
agent_4::{run_id}
```

## 10. HITL Pattern

### 10.1 Review Flow

1. Assemble draft plan.
2. Persist review package.
3. Interrupt for human review.
4. If approved, continue to build spec.
5. If rejected, normalize feedback and regenerate only affected sections.
6. Reassemble draft, persist updated review package, and review again.

### 10.2 Interrupt Payload

The interrupt payload includes:

```text
type
run_id
gate_id
review_iteration
draft_plan_path
draft_review_manifest_path
message
```

### 10.3 Resume Contract

Expected payload:

```text
gate_id: str
decision: approved | rejected
reviewer: str
comments: str
affected_sections: list[str]
section_feedback: dict
```

### 10.4 Rejection Validation

If rejected:

- `comments` must be non-empty.
- `affected_sections` must contain at least one supported section.

Supported sections:

```text
phased_plan
env_topology
diagrams
safety
```

### 10.5 Gate And Audit Updates

HITL should use the current global models:

- Create or update `gates[gate_id]` with `GateRecord`.
- Use `target_agent = AgentName.AGENT_4`.
- Use `GateStatus.PENDING` before review.
- Use `GateStatus.PASSED` for approval.
- Use `GateStatus.FAILED` for rejection that enters regeneration.
- Use `GateStatus.BLOCKED` when review iterations are exhausted.
- Append every reviewer action to `hitl_log` as `HITLLogEntry`.

### 10.6 Multi-Section Regeneration

Architecture must support rejection of multiple sections in a single cycle. For example, the reviewer can request regeneration of both `env_topology` and `diagrams`, then Agent 4 should reassemble the plan after both sections finish.

### 10.7 Loop Protection

`review_iteration` increments on every rejection. If it exceeds `max_review_iterations`, stop the loop and raise an escalation status.

## 11. Complete LangGraph State Flow

```mermaid
stateDiagram-v2
    direction TD
    [*] --> load_inputs

    load_inputs --> generate_blueprint

    generate_blueprint --> generate_phased_plan
    generate_blueprint --> generate_env_topology
    generate_blueprint --> generate_diagrams

    generate_phased_plan --> generate_safety

    generate_env_topology --> assemble_plan
    generate_diagrams --> assemble_plan
    generate_safety --> assemble_plan

    assemble_plan --> persist_review_package
    persist_review_package --> hitl_review
    hitl_review --> route_after_hitl

    route_after_hitl --> prepare_regeneration : rejected

    prepare_regeneration --> generate_phased_plan : if in sections_to_regenerate
    prepare_regeneration --> generate_env_topology : if in sections_to_regenerate
    prepare_regeneration --> generate_diagrams : if in sections_to_regenerate
    prepare_regeneration --> generate_safety : if in sections_to_regenerate

    route_after_hitl --> generate_build_spec : approved
    generate_build_spec --> persist_final_artifacts
    persist_final_artifacts --> update_global_state
    update_global_state --> [*]
```

Regeneration rules:

- `generate_safety` may need refresh when `phased_plan_body_md` changes materially.
- Unaffected branches should not rerun.
- Assembled output must always use the latest available fragment for each section.

## 12. Graph Wiring Requirements

- Initial fan-out: `generate_blueprint` fans out to `generate_phased_plan`, `generate_env_topology`, and `generate_diagrams`.
- Safety dependency: `generate_safety` depends on `generate_phased_plan`.
- Join into assembly: `assemble_plan` waits for `env_topology`, `diagrams`, and `safety`.
- Review loop: `assemble_plan -> persist_review_package -> hitl_review`.
- HITL routing: `route_after_hitl` routes by decision.
- Selective regeneration: `prepare_regeneration` drives reruns for rejected sections only.
- Approval-only finalization: `generate_build_spec` and final persistence happen only after approval.

## 13. Implementation Checklist

- [ ] Scaffold the directory structure under `app/Agents/architecture_agent/`.
- [ ] Implement `Agent4State` as defined in Section 5.
- [ ] Read Agent 4 inputs from the current `MMISGlobalState` artifact refs.
- [ ] Support `technical_spec_ref` and `functional_spec_ref` as preferred inputs.
- [ ] Support `tech_function_spec_ref` only as a compatibility fallback.
- [ ] Implement all tools in `tools/`.
- [ ] Implement each node module under `nodes/`, one file per node.
- [ ] Add `persist_review_package` and `prepare_regeneration` nodes.
- [ ] Rename any older `persist_artifacts` concept to `persist_final_artifacts`.
- [ ] Update `hitl_review` to reference `draft_plan_path`, not `output_paths`.
- [ ] Ensure generation nodes consume `section_feedback` during regeneration.
- [ ] Write Jinja2 template `migration_plan.md.j2`.
- [ ] Author all six prompt files under `prompts/`.
- [ ] Wire the graph in `graph.py` using the corrected review loop.
- [ ] Configure SQLite checkpointer with explicit `run_id` support.
- [ ] Implement interrupt and resume validation.
- [ ] Update global HITL gates using `GateRecord`.
- [ ] Append human review actions using `HITLLogEntry`.
- [ ] Append execution audit events using `PipelineRunEvent`.
- [ ] Add review iteration guardrail.
- [ ] Ensure final artifact persistence is replay-safe.
- [ ] Ensure global state updates are idempotent.

## 14. Conventions And Constraints

- Determinism: Use temperature `0` for blueprint and build spec. Use `0.2` or lower for other LLM calls.
- Schema validation: Every structured LLM output must be validated. Retry up to 3 times on schema failure.
- Mermaid validation: Every generated diagram must be validated before it is accepted.
- No upstream mutation: Upstream artifacts are read-only.
- Idempotency: Rerunning with the same `thread_id` should not create inconsistent outputs.
- Final persistence: Must be replay-safe.
- Tracing and logging: All LLM calls propagate `trace_context`. Nodes log entry/exit at INFO and decisions at DEBUG.
- Atomicity: All file writes must be atomic. Global state updates must be idempotent.

## 15. Out Of Scope

- LLM provider selection
- `MMISGlobalState` definition
- Phoenix collector setup
- Build spec consumption by Agent 5
- UI implementation for the review experience

## 16. Acceptance Criteria

Implementation is complete when:

- Draft review package is persisted before HITL interrupt.
- HITL approval continues to build spec generation.
- HITL rejection supports single-section regeneration.
- HITL rejection supports multi-section regeneration.
- Only affected sections rerun after rejection.
- Reviewer comments are reflected in regenerated content.
- Schema validators reject malformed LLM output and trigger retry.
- Mermaid validator rejects malformed diagrams and triggers retry.
- Final persistence is replay-safe across resume scenarios.
- Tracing shows root span, node spans, and branch spans.
- Review loop stops cleanly after `max_review_iterations` is exceeded.
- `MMISGlobalState` receives only final approved artifact references.
- `MMISGlobalState` updates use the existing fields in `app/mmis_global_state.py`.
- HITL review state is recorded through `gates` and `hitl_log`.

## 17. Recommended Output Files

Within the Agent 4 artifact directory, persist at minimum:

Draft review artifacts:

```text
migration_plan_draft.md
review_manifest.json
```

Final approved artifacts are stored under:

```text
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/final/
```

Files:

```text
migration_blueprint.json
architecture_decision_records.md
migration_plan.md
build_spec.json
architecture_diagram.mmd
diagrams.json
final_artifacts_manifest.json
```

The `output_paths` state object must reference only approved final artifacts and should map to:

```text
adrs_ref -> architecture_agent/artifacts/{run_id}/v1/final/architecture_decision_records.md
migration_plan_ref -> architecture_agent/artifacts/{run_id}/v1/final/migration_plan.md
build_spec_ref -> architecture_agent/artifacts/{run_id}/v1/final/build_spec.json
architecture_diagram_ref -> architecture_agent/artifacts/{run_id}/v1/final/architecture_diagram.mmd
diagram_ref -> architecture_agent/artifacts/{run_id}/v1/final/diagrams.json
final_artifacts_ref -> architecture_agent/artifacts/{run_id}/v1/final/final_artifacts_manifest.json
```

## 18. Summary Of The HITL Fix

This architecture corrects the workflow in five important ways:

- Review happens on a persisted draft, not a missing file reference.
- Reviewer feedback is explicitly captured and used in regeneration.
- Multiple rejected sections can rerun in one cycle.
- Draft and final persistence are separated cleanly.
- Review loops are bounded, auditable, and resume-safe.
