# Agent 4 Remediation Ticket Plan

Created: 2026-07-03  
Scope: Fix issues reported from `workspace/input3_agent4_pre_hitl_check/output/docs/agent4_review_findings_report.md`  
Target package: `app/Agents/architecture_agent`

## Objective

Bring Agent 4 from the current review score of 5.5/10 to an 8+/10 implementation by fixing evidence loss, manifest identity drift, weak validation, HITL audit gaps, prompt gaps, and Agent 5 handoff readiness.

This plan is ticket-wise and implementation-oriented. Each ticket includes priority, owner area, files, implementation notes, acceptance criteria, and verification.

## Priority Order

| Priority | Tickets | Why |
|---|---|---|
| P0 | A4-FIX-001 to A4-FIX-005 | These fix evidence loss and job identity drift, the biggest correctness issues. |
| P1 | A4-FIX-006 to A4-FIX-010 | These strengthen validation, critique, prompts, and Agent 5 handoff. |
| P2 | A4-FIX-011 to A4-FIX-014 | These improve graph fidelity, auditability, HITL behavior, and review iteration history. |
| P3 | A4-FIX-015 to A4-FIX-018 | These add regression tests, docs, and upstream contract recommendations. |

## P0 Tickets

### A4-FIX-001: Add Canonical Upstream Artifact Normalization

Priority: P0  
Type: Architecture and data contract fix  
Primary files:

```text
app/Agents/architecture_agent/tools/upstream_normalizer.py
app/Agents/architecture_agent/nodes/load_inputs.py
app/Agents/architecture_agent/state.py
```

Problem:

Agent 4 expects flattened fields such as `pipeline_technical_mapping`, `business_constraints`, `known_data_quality_issues`, `transformation_step_catalog`, and `column_level_lineage`. The actual `input3` artifacts store evidence in nested and alternate paths, so Agent 4 falsely reports that key evidence is missing.

Implementation:

1. Create `tools/upstream_normalizer.py`.
2. Add a function:

```python
def normalize_upstream_artifacts(
    analysis_report: dict,
    technical_spec: dict,
    functional_spec: dict,
    future_state_brief: dict,
) -> dict:
    ...
```

3. Return a canonical structure with at least:

```text
schema_definitions
column_level_lineage
transformation_step_catalog
pseudocode_steps
business_rules
business_constraints
traceability_matrix
open_questions
source_inventory
dq_issues
error_patterns
target_job_catalog
operational_profile
target_context
future_state_ranked_options
future_state_selected_option
future_state_pattern_classifications
```

4. Map known `input3` paths:

```text
technical_spec.technical_spec.schema_definitions -> schema_definitions
technical_spec.technical_spec.lineage -> column_level_lineage
technical_spec.technical_spec.pseudocode -> pseudocode_steps
legacy_analysis_report.transformation_steps -> transformation_step_catalog
technical_spec.traceability_matrix -> traceability_matrix
functional_spec.traceability_matrix -> traceability_matrix
functional_spec.functional_spec.constraints -> business_constraints
functional_spec.business_rules -> business_rules
legacy_analysis_report.source_inventory or technical_spec.source_inventory -> source_inventory
technical_spec.technical_spec.dq_issues -> dq_issues
technical_spec.technical_spec.error_patterns -> error_patterns
```

5. Store the canonical object in Agent 4 state as `canonical_inputs`.
6. Persist a debug artifact:

```text
canonical_upstream_inputs.json
```

Acceptance criteria:

- `canonical_inputs.traceability_matrix` contains the combined technical and functional traceability rows.
- `canonical_inputs.transformation_step_catalog` contains Agent 1 transformation steps when Agent 2 does not provide a flattened catalog.
- `canonical_inputs.business_constraints` contains `functional_spec.functional_spec.constraints`.
- The implementation-readiness section no longer says structured traceability or transformation steps are unavailable when they exist.

Verification:

```powershell
python -m app.Agents.architecture_agent.run_agent4_local `
  --run-id input3_agent4_normalization_check `
  --workspace-path workspace `
  --analysis-report-ref workspace/input3/legacy_analysis_report.json `
  --technical-spec-ref workspace/input3/technical_spec_v1.json `
  --functional-spec-ref workspace/input3/functional_spec_v1.json `
  --future-state-brief-ref workspace/input3/COBOL-repo-005-agent3-manual-test_future_state_brief.json `
  --skip-hitl
```

### A4-FIX-002: Refactor Implementation Readiness To Use Canonical Inputs

Priority: P0  
Type: Generation correctness fix  
Primary file:

```text
app/Agents/architecture_agent/nodes/generate_implementation_readiness.py
```

Problem:

The deterministic readiness generator reads the wrong paths and produces false blockers:

- "No structured traceability records were available"
- "No target-output mapping was available"
- "No transformation step catalog was available"
- "No structured business-rule decisions were available"

Implementation:

1. Change readiness helper functions to read from `state["canonical_inputs"]` first.
2. Keep direct legacy paths as fallback only.
3. Add tables for:
   - source inventory summary
   - transformation step preservation
   - business constraints
   - business rules
   - traceability coverage
   - schema and contract readiness
   - open questions and HITL decisions
4. Make "No X available" statements conditional on canonical evidence counts being zero.
5. Separate true blockers from evidence warnings:
   - true blocker: no stable migration units
   - warning: no target job catalog
   - warning: no final target platform approval

Acceptance criteria:

- For `input3`, readiness cites transformation steps and business constraints.
- Readiness reports traceability row counts instead of saying traceability is unavailable.
- Readiness still blocks Agent 5 if no target implementation units are available, but explains that the blocker is missing target-job mapping, not missing all evidence.

Verification:

```powershell
Select-String -Path workspace\input3_agent4_normalization_check\output\docs\implementation_readiness_fragment.md -Pattern "No structured traceability records were available"
```

Expected: no match.

### A4-FIX-003: Preserve Manifest Job Identity In Blueprint

Priority: P0  
Type: Validation and generation correctness fix  
Primary files:

```text
app/Agents/architecture_agent/nodes/generate_blueprint.py
app/Agents/architecture_agent/tools/json_validator.py
app/Agents/architecture_agent/prompts/blueprint.md
```

Problem:

The manifest contains real job IDs, but the blueprint output replaces them with `manifest_job_ordinal_001` through `manifest_job_ordinal_073`.

Implementation:

1. Add a validator:

```python
def validate_blueprint_against_manifest(blueprint: dict, manifest: dict) -> None:
    ...
```

2. Enforce:
   - every assignment `(pipeline_id, job_id)` exists in manifest
   - no manifest job is missing
   - no extra job is assigned
   - job IDs match exact case
3. In `generate_blueprint`, prefer deterministic assignment for job IDs and phases.
4. If LLM is enabled, allow LLM to enrich only:
   - rationale
   - phase objective wording
   - future-state constraints
5. Update `prompts/blueprint.md` with:

```text
Never synthesize, ordinalize, rename, normalize case, abbreviate, or replace manifest job IDs.
Every assignment must copy `pipeline_id` and `job_id` exactly from Manifest.pipelines[].jobs[].
If manifest job IDs are unavailable, return a blocking error rather than inventing placeholders.
```

Acceptance criteria:

- `migration_blueprint.json` uses real manifest job IDs.
- `manifest_job_ordinal` does not appear in blueprint, plan, diagrams, safety, or build spec unless the manifest truly lacks job IDs.
- Blueprint validation fails if the LLM replaces job IDs.

Verification:

```powershell
Select-String -Path workspace\input3_agent4_normalization_check\output\docs\migration_blueprint.json -Pattern "manifest_job_ordinal"
```

Expected: no match.

### A4-FIX-004: Improve Manifest Derivation And Migration Unit Classification

Priority: P0  
Type: Upstream resilience fix  
Primary files:

```text
app/Agents/architecture_agent/nodes/load_inputs.py
app/Agents/architecture_agent/tools/manifest_derivation.py
```

Problem:

When `manifest_ref` is missing, Agent 4 derives jobs from source file stems. For `input3`, this includes repository assets such as build files, mobile resources, UI files, test files, and config files as migration jobs.

Implementation:

1. Move manifest derivation out of `load_inputs.py` into `tools/manifest_derivation.py`.
2. Classify each source record:
   - `migration_program`
   - `copybook_contract`
   - `schema_contract`
   - `service_contract`
   - `config`
   - `build_file`
   - `test`
   - `ui_or_mobile_asset`
   - `unknown_supporting_artifact`
3. Only create manifest jobs for `migration_program` and approved migration-unit classes.
4. Add `supporting_artifacts` to the derived manifest for non-job artifacts.
5. Prefer workflow/session metadata or explicit `execution_metadata.orchestration_metadata.workflows` over source file stems.
6. If no reliable migration units exist, create a blocking manifest-quality warning instead of pretending all files are jobs.

Acceptance criteria:

- Derived manifest separates migration jobs from supporting artifacts.
- Build files, Android resources, icons, and UI layouts do not become migration jobs.
- The manifest includes enough source refs for Agent 5 traceability.

Verification:

```powershell
python -c "import json; d=json.load(open('workspace/input3_agent4_normalization_check/output/docs/manifest.json', encoding='utf-8')); print(len(d['pipelines'][0].get('jobs', []))); print(len(d['pipelines'][0].get('supporting_artifacts', [])))"
```

### A4-FIX-005: Add Coverage Guardrails To Pre-HITL Critique

Priority: P0  
Type: Quality gate fix  
Primary files:

```text
app/Agents/architecture_agent/nodes/critique_review.py
app/Agents/architecture_agent/prompts/critique_review.md
```

Problem:

The automated pre-HITL critique approved the draft even though Agent 4 missed available upstream evidence.

Implementation:

1. Add deterministic coverage checks:

```text
canonical traceability count > 0 but readiness says no traceability
canonical transformation step count > 0 but readiness says no transformation catalog
canonical business constraints count > 0 but readiness says no business-rule decisions
manifest job IDs exist but blueprint uses ordinal placeholders
```

2. Reject with affected sections:
   - `implementation_readiness`
   - `phased_plan`
   - `diagrams`
   - `safety`
3. Include concrete evidence counts in critique comments.
4. Update critique prompt to explicitly compare raw upstream paths and canonical counts.

Acceptance criteria:

- The pre-HITL critique rejects drafts with false "No structured X" statements.
- Rejection comments point to exact source counts and sections to regenerate.
- The critique no longer approves an evidence-loss draft.

Verification:

Run once with the old broken readiness behavior in a regression fixture and confirm rejection.

## P1 Tickets

### A4-FIX-006: Strengthen Structured Validators

Priority: P1  
Type: Validation hardening  
Primary file:

```text
app/Agents/architecture_agent/tools/json_validator.py
```

Implementation:

1. Add semantic validation for blueprint:
   - exact manifest coverage
   - allowed phase keys
   - no placeholders when manifest has IDs
   - rationale non-empty
2. Add semantic validation for build spec:
   - implementation units map to approved blueprint assignments
   - source job IDs exist
   - unresolved HITL prerequisites are represented
   - validation plan includes reconciliation checks
   - source refs include migration plan, technical spec, functional spec, future-state brief, and blueprint
3. Add readable validation error messages.

Acceptance criteria:

- Invalid blueprint/build spec fails before persistence.
- Errors include the failing job or field path.

### A4-FIX-007: Add Validation Retry Loop For LLM Outputs

Priority: P1  
Type: Reliability fix  
Primary files:

```text
app/Agents/architecture_agent/tools/llm_prompting.py
app/Agents/architecture_agent/nodes/generate_blueprint.py
app/Agents/architecture_agent/nodes/generate_diagrams.py
app/Agents/architecture_agent/nodes/generate_build_spec.py
```

Problem:

Transient API failures are retried, but semantic validation failures are not retried with corrective feedback.

Implementation:

1. Add helper:

```python
def invoke_with_validation_retry(
    build_prompt_fn,
    parse_fn,
    validate_fn,
    max_attempts=3,
) -> Any:
    ...
```

2. On validation failure, retry with:
   - original instruction
   - validation error
   - "Return corrected JSON only"
3. Record retry count in state metadata.

Acceptance criteria:

- Structured generation retries on invalid JSON shape and semantic validation errors.
- After max attempts, node fails with the full validation context.

### A4-FIX-008: Upgrade Agent 5 Build Spec Handoff

Priority: P1  
Type: Downstream handoff fix  
Primary files:

```text
app/Agents/architecture_agent/nodes/generate_build_spec.py
app/Agents/architecture_agent/prompts/build_spec.md
app/Agents/architecture_agent/tools/json_validator.py
```

Implementation:

Build spec implementation units must include:

```text
unit_id
pipeline_id
source_jobs
source_files
transformation_step_ids
business_rule_ids
schema_refs
target_components
target_services
expected_artifact_types
implementation_prerequisites
hitl_prerequisites
acceptance_criteria
validation_checks
```

Acceptance criteria:

- Agent 5 can identify exactly which source jobs and transformation steps each unit covers.
- Missing target platform approval is represented as a prerequisite, not ignored.
- Build spec validation fails if source job identity is missing.

### A4-FIX-009: Add Target Selection Policy

Priority: P1  
Type: Architecture decision handling  
Primary files:

```text
app/Agents/architecture_agent/tools/future_state.py
app/Agents/architecture_agent/nodes/generate_env_topology.py
app/Agents/architecture_agent/nodes/generate_architecture_reasoning.py
app/Agents/architecture_agent/prompts/env_topology.md
app/Agents/architecture_agent/prompts/architecture_reasoning.md
```

Problem:

The project brief is GCP-oriented, but Agent 3 leaves `selected_option_rank` null. Agent 4 becomes provider-neutral, which is safe but not deployable.

Implementation:

1. Add target selection status:

```text
approved
candidate_recommended
blocked_pending_hitl
unknown
```

2. Use precedence:
   - explicit `target_config`
   - Agent 3 direct `target_platform`
   - Agent 3 selected option rank
   - top-ranked option as candidate only
3. Generate two-layer topology when candidate-only:
   - provider-neutral baseline
   - recommended concrete candidate architecture labeled `NOT APPROVED`
4. Add HITL decision table to promote candidate to approved.

Acceptance criteria:

- Agent 4 no longer produces only generic topology when a top-ranked candidate exists.
- It does not misstate a candidate as approved.

### A4-FIX-010: Upgrade Prompt Set For Evidence Coverage

Priority: P1  
Type: Prompt quality fix  
Primary files:

```text
app/Agents/architecture_agent/prompts/blueprint.md
app/Agents/architecture_agent/prompts/phased_plan.md
app/Agents/architecture_agent/prompts/implementation_readiness.md
app/Agents/architecture_agent/prompts/critique_review.md
app/Agents/architecture_agent/prompts/env_topology.md
app/Agents/architecture_agent/prompts/build_spec.md
```

Implementation:

1. Require exact manifest job ID preservation.
2. Require evidence references for job-level actions.
3. Require coverage-gap detection when seed fragments miss raw upstream evidence.
4. Require target candidate/approved language.
5. Require Agent 5 handoff fields in build spec.

Acceptance criteria:

- Prompts contain explicit "do not ordinalize job IDs" language.
- Prompts require upstream ID references where available.
- Prompts distinguish approved target stack from candidate target stack.

## P2 Tickets

### A4-FIX-011: Preserve Review Iteration Artifacts

Priority: P2  
Type: Auditability fix  
Primary file:

```text
app/Agents/architecture_agent/nodes/persist_review_package.py
```

Implementation:

1. Write iteration-specific draft files:

```text
migration_plan_draft_iter_00.md
review_manifest_iter_00.json
migration_plan_draft_iter_01.md
review_manifest_iter_01.json
```

2. Continue writing latest aliases:

```text
migration_plan_draft.md
review_manifest.json
```

3. Include previous draft refs in review manifest history.

Acceptance criteria:

- Rejected and regenerated drafts are both available.
- Review history can compare iterations.

### A4-FIX-012: Improve HITL Gate State Before Review

Priority: P2  
Type: HITL architecture fix  
Primary files:

```text
app/Agents/architecture_agent/nodes/persist_review_package.py
app/Agents/architecture_agent/nodes/hitl_review.py
app/Agents/architecture_agent/nodes/prepare_regeneration.py
app/Agents/architecture_agent/nodes/update_global_state.py
```

Implementation:

1. Create/update `GateRecord` with `PENDING` before human review.
2. On rejection:
   - append `HITLLogEntry`
   - set gate status to `FAILED` or regeneration status
   - record affected sections
3. On max-review exhaustion:
   - set gate status to `BLOCKED`
   - add error record
4. Keep CLI mode, but isolate it behind an adapter so production interrupt can replace it.

Acceptance criteria:

- Global state contains a pending review gate before approval.
- Rejections are auditable, not only final approvals.

### A4-FIX-013: Add LangGraph Interrupt Payload Adapter

Priority: P2  
Type: Production HITL readiness  
Primary files:

```text
app/Agents/architecture_agent/nodes/hitl_review.py
app/Agents/architecture_agent/graph.py
app/Agents/architecture_agent/run_agent4_local.py
```

Implementation:

1. Add a mode:
   - `local_cli`
   - `interrupt_payload`
2. In interrupt mode, return a payload:

```text
type
run_id
gate_id
review_iteration
draft_plan_path
draft_review_manifest_path
message
allowed_sections
```

3. Validate resume payload:

```text
decision
reviewer
comments
affected_sections
section_feedback
```

Acceptance criteria:

- Local CLI still works.
- Graph can pause with a structured review payload in non-CLI mode.

### A4-FIX-014: Revisit Graph Branching And Selective Regeneration

Priority: P2  
Type: Workflow architecture cleanup  
Primary file:

```text
app/Agents/architecture_agent/graph.py
```

Implementation:

1. Document the current sequential dependency chain.
2. If feasible, restore controlled fan-out:
   - blueprint -> phased plan
   - blueprint -> env topology
   - phased plan + env topology -> implementation readiness
   - phased plan + env topology + readiness -> diagrams
   - phased plan + readiness -> safety
3. Replace the monolithic `regenerate_selected_sections` function with clearer branch logic or smaller helper functions.
4. Ensure unaffected sections are preserved.

Acceptance criteria:

- Regeneration of one section does not rerun unrelated sections.
- The graph is either parallel as intended or documented as intentionally sequential with reasons.

## P3 Tickets

### A4-FIX-015: Add Regression Fixtures For input3

Priority: P3  
Type: Test coverage  
Primary folders:

```text
workspace/input3
app/Agents/architecture_agent/tests/
```

Implementation:

1. Add tests for canonical normalization.
2. Add tests for blueprint manifest coverage.
3. Add tests for readiness coverage statements.
4. Add tests for critique rejection when coverage is lost.

Acceptance criteria:

- Tests fail on the current broken behavior.
- Tests pass after P0 fixes.

Suggested test names:

```text
test_normalizer_extracts_input3_nested_specs
test_blueprint_preserves_manifest_job_ids
test_readiness_does_not_false_claim_missing_traceability
test_critique_rejects_evidence_loss
```

### A4-FIX-016: Add Golden Output Quality Checks

Priority: P3  
Type: Quality automation  
Primary file:

```text
app/Agents/architecture_agent/tools/output_quality_checks.py
```

Implementation:

Create checks for:

- no `manifest_job_ordinal` when manifest has real job IDs
- no false "No structured X available" statements
- exact diagram key set
- source refs present
- HITL_REQUIRED used only for unknown decisions
- target candidate not stated as approved

Acceptance criteria:

- Quality checks can run against an output directory.
- Failed checks list file and line context.

### A4-FIX-017: Document Upstream Contract Requirements For Agents 1-3

Priority: P3  
Type: Cross-agent contract documentation  
Primary file:

```text
app/Agents/architecture_agent/upstream_contract_requirements.md
```

Implementation:

Document what Agent 4 needs from:

Agent 1:

- migration unit inventory
- source file classification
- workflow/job boundaries
- dependency graph
- lineage collapse status

Agent 2:

- canonical target job catalog
- transformation step catalog
- schema definitions
- business constraints
- acceptance criteria
- traceability matrix

Agent 3:

- target selection status
- ranked candidate options
- selected target if approved
- sizing and SLA evidence
- architecture decisions needed

Acceptance criteria:

- Contract doc gives exact JSON field names and examples.
- It distinguishes required, optional, and HITL-gated fields.

### A4-FIX-018: Regenerate And Re-Review input3 Output

Priority: P3  
Type: End-to-end validation  
Primary output folder:

```text
workspace/input3_agent4_remediation_check/output/docs
```

Implementation:

1. Run Agent 4 after fixes.
2. Produce a new pre-HITL output.
3. Compare against the old report.
4. Create a new review report.

Acceptance criteria:

- Overall score is 8.0 or higher.
- Real job IDs are preserved.
- Nested technical and functional evidence is reflected in the plan.
- Critique does not approve evidence-loss drafts.
- Agent 5 handoff blockers are explicit and accurate.

## Suggested Implementation Sequence

1. Implement A4-FIX-001.
2. Implement A4-FIX-002.
3. Implement A4-FIX-003.
4. Implement A4-FIX-004.
5. Implement A4-FIX-005.
6. Run `input3` pre-HITL regeneration and inspect output.
7. Implement A4-FIX-006 through A4-FIX-010.
8. Implement audit/HITL improvements A4-FIX-011 through A4-FIX-014.
9. Add tests and docs A4-FIX-015 through A4-FIX-017.
10. Run A4-FIX-018 as the final verification.

## Definition Of Done

Agent 4 remediation is complete when:

- `input3` output no longer loses nested Agent 2 evidence.
- Blueprint assignments preserve real manifest job IDs.
- Manifest derivation does not treat every repository file as a migration job.
- Pre-HITL critique catches evidence coverage loss.
- Build spec contains enough source-backed implementation detail for Agent 5.
- HITL review gates are auditable before and after human decisions.
- Review iterations are persisted separately.
- Target stack status is explicit: approved, candidate, blocked, or unknown.
- Regression tests cover the `input3` failure mode.
- A regenerated review report rates Agent 4 at 8.0/10 or higher.

