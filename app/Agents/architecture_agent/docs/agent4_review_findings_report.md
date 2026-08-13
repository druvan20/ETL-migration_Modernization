# Agent 4 Review Findings Report

Review date: 2026-07-03  
Reviewed inputs: `workspace/input3`  
Reviewed output: `workspace/input3_agent4_pre_hitl_check/output/docs`  
Reviewed Agent 4 implementation: `app/Agents/architecture_agent`

## Executive Assessment

Overall rating: **5.5 / 10**

Agent 4 has a useful skeleton: it loads upstream artifacts, creates a phased architecture plan, persists a pre-HITL review package, keeps final artifacts behind approval, and adds an implementation-readiness section that is intended to protect Agent 5 from vague migration prose.

The current `input3_agent4_pre_hitl_check` output is not good enough for Agent 5 handoff. The largest issue is not formatting; it is evidence loss. Agent 4 missed nested Agent 2 structures and therefore claimed that no structured traceability, target-output mapping, transformation catalog, or business constraints were available. The output then compensates with large provider-neutral architecture text and placeholder workload IDs.

Component ratings:

| Area | Rating | Reason |
|---|---:|---|
| Agent 4 workflow architecture | 6.0 / 10 | Good persistence and HITL separation, but implemented graph is sequential, not the intended parallel fan-out; HITL is CLI-style rather than true interrupt/auditable gate-first flow. |
| Input interpretation | 4.0 / 10 | Fails to normalize the actual `technical_spec_v1.json` and `functional_spec_v1.json` nested schemas. |
| Output quality | 5.0 / 10 | Contains useful risk language and source-aware COBOL/CICS content, but uses ordinal job placeholders and repeatedly says evidence is missing when the inputs contain it. |
| Prompt quality | 6.0 / 10 | Prompts include good anti-hallucination instructions, but they do not require exact upstream ID coverage or schema-shape normalization. |
| Agent 5 readiness | 3.5 / 10 | Pre-HITL output correctly has no final build spec, but the draft itself blocks Agent 5 because it loses mappings, step IDs, and stable workload identities. |

## What Agent 4 Is Doing

Agent 4 currently runs this implemented sequence:

1. `load_inputs`
2. `generate_blueprint`
3. `generate_phased_plan`
4. `generate_env_topology`
5. `generate_implementation_readiness`
6. `generate_diagrams`
7. `generate_safety`
8. `generate_architecture_reasoning`
9. `assemble_plan`
10. `critique_review`
11. `persist_review_package`
12. `hitl_review`
13. If approved: `generate_build_spec`, `persist_final_artifacts`, `update_global_state`
14. If rejected: `prepare_regeneration`, selective regeneration, then critique/review again

The original Agent 4 guide describes a parallel fan-out after blueprint generation. The actual graph is mostly sequential. That makes dependency handling simpler, but it diverges from the intended architecture and increases latency. More importantly, the graph added a pre-HITL automated `critique_review` loop, which can be helpful, but in this run it approved the draft despite major evidence-shape misses.

## Input Understanding

The input set contains:

| File | Key evidence |
|---|---|
| `legacy_analysis_report.json` | 84 legacy sources, 116 transformation steps, 11 business rules, 4 schema inventory entries, no column-level lineage, no DQ metadata. |
| `technical_spec_v1.json` | Nested `technical_spec` with 4 schema definitions, 116 lineage rows, 116 pseudocode entries, execution order, 552 traceability rows, 1133 open questions. |
| `functional_spec_v1.json` | Nested `functional_spec` with constraints, glossary, narrative, diagrams, 11 top-level business rules, 1202 traceability rows. |
| `COBOL-repo-005-agent3-manual-test_future_state_brief.json` | Ranked target options with GCP first, selected option unset, 116 high-effort redesign classifications, architecture decisions still needed. |

The output understood some high-level business semantics: COBOL/CICS balance lookup, fixed-width fields, six-account response limit, five-character contact IDs, nine-character account numbers, 7+2 balance precision, ten-character dates, account ordering, transaction indicator behavior.

But it failed to consume the structured schema correctly. Agent 4 expected flattened fields such as `technical_spec.transformation_step_catalog`, `known_data_quality_issues`, `pipeline_technical_mapping`, `functional_spec.business_constraints`, and `global_acceptance_criteria`. The actual files use nested structures:

- `technical_spec.schema_definitions`
- `technical_spec.lineage`
- `technical_spec.pseudocode`
- top-level `traceability_matrix`
- top-level `business_rules`
- `functional_spec.constraints`
- `functional_spec.glossary`

Because of this mismatch, `implementation_readiness_fragment.md` incorrectly says:

- "No structured traceability records were available"
- "No target-output mapping was available"
- "No transformation step catalog was available"
- "No structured business-rule decisions were available"

Those statements are not fully true for `input3`.

## Output Findings

### 1. Critical: Stable workload identity was lost

`manifest.json` contains real job IDs such as `CICSWebServicesTemplate`, `DRIVER2`, `GETBAL`, `REQBAL`, `RESBAL`, `DBANK01P`, `READADDR`, and others.

`migration_blueprint.json` replaces all of them with `manifest_job_ordinal_001` through `manifest_job_ordinal_073`.

Impact:

- Agent 5 cannot map implementation units back to source files or programs.
- Reviewers cannot tell which phase covers which real legacy component.
- Diagrams and safety text become generic and difficult to verify.
- This breaks the "assign every manifest job exactly once" spirit because assignment no longer preserves the manifest job identity.

Likely cause:

- The LLM blueprint generation saw a summarized/truncated manifest or chose to abstract it.
- The prompt did not explicitly forbid placeholder replacement when real job IDs exist.
- The validator checks only uniqueness and phase validity, not whether assignments match manifest job IDs exactly.

Fix:

- Add a validator rule: every `(pipeline_id, job_id)` in `blueprint.job_phase_assignments` must exactly match one manifest job.
- Add prompt language: "Never replace manifest job IDs with ordinal or synthetic placeholders. If job IDs are present, copy them exactly."
- Prefer deterministic blueprint generation for job assignment and allow LLM only to enrich rationales.

### 2. Critical: Agent 2 nested schema is not normalized

The current deterministic implementation-readiness helpers look for fields that are not present in this input shape:

- `pipeline_technical_mapping`
- `business_constraints`
- `global_acceptance_criteria`
- `known_data_quality_issues`
- `transformation_step_catalog`
- `column_level_lineage`
- top-level `schema_definitions`

The actual data lives under nested paths and alternate names.

Impact:

- Implementation readiness falsely blocks Agent 5 due to "missing" evidence.
- Source-backed transformation steps are not listed in readiness tables.
- Business constraints and traceability are underused.
- The migration plan loses much of the value produced by Agents 1 and 2.

Fix:

- Add a normalization layer in `load_inputs` or a dedicated `normalize_upstream_artifacts` node.
- Convert supported spec versions into an Agent 4 canonical contract:
  - `schema_definitions = technical_spec.technical_spec.schema_definitions`
  - `column_level_lineage = technical_spec.technical_spec.lineage`
  - `transformation_step_catalog = technical_spec.technical_spec.pseudocode` plus `legacy_analysis_report.transformation_steps`
  - `business_constraints = functional_spec.functional_spec.constraints`
  - `business_rules = functional_spec.business_rules`
  - `traceability_matrix = technical_spec.traceability_matrix + functional_spec.traceability_matrix`
- Fail loudly when required canonical fields are missing rather than silently producing "manual review" placeholders.

### 3. High: Manifest derivation treats repository files as migration jobs

The derived manifest has 73 jobs. Many appear to be source files or application artifacts rather than ETL jobs, for example Gradle files, Android resources, icons, layouts, Java/Kotlin app classes, and config files.

Impact:

- Architecture planning is scoped to repository artifacts instead of deployable migration workloads.
- Phase counts and effort are inflated.
- Generated diagrams and safety controls become noisy.

Fix:

- Agent 1 should produce an explicit `workflows` or `migration_units` list.
- Agent 4 should not fall back from missing manifest to "all legacy source file stems" without classification.
- Manifest derivation should classify records as `program`, `copybook`, `contract`, `config`, `mobile_ui`, `build_file`, `test`, etc., and only migration units should become jobs.

### 4. High: Project requirement and Agent 3 target selection conflict

The system requirement says the target stack is GCP-oriented: PySpark on GCP, Dataproc, BigQuery, Cloud Composer, GCS, with other platforms possible based on input.

Agent 3 ranked `GCP Dataproc + BigQuery + Cloud Composer` first but did not set `selected_option_rank`. Agent 4 therefore kept the architecture provider-neutral and marked final platform binding as `HITL_REQUIRED`.

This is defensible from an evidence-safety standpoint, but it weakens the Architecture Agent's expected output: a deployable cloud architecture and phased migration plan.

Fix options:

- If the project brief is authoritative, Agent 3 must set `selected_option_rank = 1` or `target_platform = GCP Dataproc + BigQuery + Cloud Composer`.
- If target selection must be human-approved, Agent 4 should produce two layers:
  - provider-neutral controls
  - a clearly labeled recommended GCP concrete architecture candidate
- `target_config` should be able to override Agent 3 candidate-only ambiguity.

### 5. High: Pre-HITL critique approved a draft with major evidence misses

`review_manifest.json` says the pre-HITL critique approved the draft. It treated the missing readiness data as acceptable because the readiness fragment itself said the data was unavailable.

Impact:

- The automated reviewer can reinforce upstream normalization bugs.
- It checks preservation of what Agent 4 extracted, but not whether Agent 4 extracted all available upstream facts.

Fix:

- Critique must compare generated readiness coverage against raw upstream counts:
  - technical traceability rows: 552
  - functional traceability rows: 1202
  - legacy transformation steps: 116
  - functional constraints: 11
  - business rules: 11
- Reject if the draft says "No structured X available" while the raw upstream artifact contains structured X under a known alternate path.

### 6. Medium: Graph does not match intended parallel architecture

The original Agent 4 guide describes fan-out after blueprint generation:

- phased plan
- environment topology
- diagrams

The implemented graph is sequential:

- phased plan -> env topology -> implementation readiness -> diagrams -> safety -> architecture reasoning

Impact:

- Slower execution.
- Less faithful to intended architecture.
- Selective regeneration is a manual Python function, not LangGraph conditional branch fan-out.

Fix:

- Keep sequential dependencies only where needed:
  - diagrams can depend on env topology and phased plan.
  - safety can depend on phased plan and readiness.
  - readiness can depend on normalized specs and plan.
- Use LangGraph branch/join semantics or clearly document why sequential is intentional.

### 7. Medium: Structured LLM outputs are under-validated

`validate_blueprint` checks required top-level keys, phase keys, uniqueness, and non-empty assignments. It does not check:

- assignment completeness against manifest
- no extra assignments
- exact manifest job identity preservation
- rationales cite source evidence
- target selections align with Agent 3 selected/candidate status

`validate_build_spec` is also very light. It does not ensure Agent 5 receives parser controls, schema constraints, business rule IDs, acceptance criteria, lineage refs, or implementation prerequisites.

Fix:

- Add schema-level and semantic validators.
- Add manifest coverage validation.
- Add source evidence coverage validation.
- Add build-spec completeness gates before final persistence.

### 8. Medium: Retry policy does not cover semantic/schema validation failures

The LLM wrapper retries transient API failures. Node-level LLM parsing/validation failures are not retried with corrective prompts, even though the Agent 4 guide says structured outputs should retry up to three times on schema failure.

Fix:

- Wrap each structured generation node in a validation retry loop.
- Include validation error details in the retry prompt.
- Record retry attempts in `llm_task_configs` or node audit metadata.

### 9. Medium: Draft review files are overwritten per iteration

`persist_review_package` writes `migration_plan_draft.md` and `review_manifest.json` with stable names. That is simple, but it does not preserve iteration-specific drafts.

Impact:

- Review history is harder to audit.
- A reviewer cannot compare rejected version 0 with regenerated version 1 unless external versioning exists.

Fix:

- Write `migration_plan_draft_iter_00.md`, `migration_plan_draft_iter_01.md`, etc.
- Keep `migration_plan_draft.md` as a pointer/latest copy if desired.

### 10. Medium: HITL is local CLI, not a production interrupt contract

`hitl_review` prompts on stdin and returns reviewer decision. It does not itself create a pending gate before review. `update_global_state` writes approval only after final persistence.

Impact:

- Works locally, but not as a production-grade HITL surface.
- Gate state is incomplete before human review.

Fix:

- Use LangGraph `interrupt` payload for review.
- Persist a `GateRecord` with `PENDING` status before waiting for human review.
- On rejection, append `HITLLogEntry` and update gate status before regeneration.

## Prompt Flaws And Improvements

### Blueprint prompt

Problem:

- It says assign every manifest job exactly once, but does not say job IDs must be copied exactly.
- It allows the LLM to own assignment logic that should be deterministic.

Improve with:

```text
For every assignment, `pipeline_id` and `job_id` must exactly match a job from Manifest.pipelines[].jobs[].
Do not synthesize, rename, ordinalize, normalize case, abbreviate, or replace manifest job IDs.
If a manifest job lacks a usable ID, return an error object with `needs_manifest_repair: true`; do not invent placeholders.
```

### Phased plan prompt

Problem:

- It asks for actions but not evidence mapping.
- It does not require phase tasks to cite job IDs, transformation step IDs, business rule IDs, and source refs.

Improve with:

```text
Each job-level action must include the exact manifest `job_id` and at least one upstream evidence reference when available:
- transformation step ID
- business rule ID
- source file ID/path
- traceability matrix row reference
If no evidence is available, mark `EVIDENCE_GAP` and state the missing upstream field.
```

### Implementation readiness prompt

Problem:

- It assumes the seed is authoritative. If the seed is incomplete because normalization failed, the LLM is told not to fix it.

Improve with:

```text
Before adding notes, verify whether the seed omits structured facts that are present in the raw upstream JSON under alternate paths.
If the seed says no data is available but raw upstream JSON contains relevant fields, return a `Coverage Gap` section naming the exact upstream paths and counts.
Do not approve readiness when source-backed structures were skipped by schema-path mismatch.
```

### Critique prompt

Problem:

- It focuses on parser/datatype drift, but not coverage parity between upstream artifacts and the generated readiness section.

Improve with:

```text
Reject if the draft or readiness fragment claims a class of evidence is unavailable while any supplied upstream artifact contains that evidence under a known path.
Check these paths explicitly:
- technical_spec.technical_spec.schema_definitions
- technical_spec.technical_spec.lineage
- technical_spec.technical_spec.pseudocode
- technical_spec.traceability_matrix
- functional_spec.functional_spec.constraints
- functional_spec.business_rules
- functional_spec.traceability_matrix
- legacy_analysis_report.transformation_steps
```

### Environment topology prompt

Problem:

- It becomes too provider-neutral and long when Agent 3 leaves target selection unresolved.

Improve with:

```text
When target selection is candidate-only, produce:
1. provider-neutral control baseline
2. recommended concrete candidate architecture for the top-ranked option, clearly labeled NOT APPROVED
3. HITL decision table required to promote the candidate to approved architecture
```

### Build spec prompt

Problem:

- It does not require enough structured handoff detail for Agent 5.

Improve with:

```text
Every implementation unit must include:
- exact source job IDs
- source file refs
- transformation step IDs
- business rule IDs
- schema/table/contract refs
- validation checks
- unresolved HITL prerequisites
- target component name
- expected generated artifact types
Reject or mark blocked if these cannot be mapped from approved artifacts.
```

## Previous-Agent Gaps

### Agent 1 gaps

Agent 1 appears to have scanned and parsed the repository broadly, but did not produce a clean migration-unit/workflow inventory for Agent 4. It exposed many source files and application assets, but not a curated set of deployable ETL migration jobs.

Missing or weak:

- explicit workflow/job boundaries
- classification of files into migration workload vs support artifact vs UI/mobile/client/build/test/config
- source-to-target data contract grouping
- column-level lineage collapsed to final source-target paths
- runtime/schedule/dependency extraction

Agent 4 had to derive a manifest from legacy source file stems, which is not reliable.

### Agent 2 gaps

Agent 2 produced rich JSON, but the schema shape does not match Agent 4's expected contract.

Missing or weak:

- no canonical `pipeline_technical_mapping` for Agent 4/5
- no top-level `transformation_step_catalog`; equivalent data exists as nested `technical_spec.pseudocode` and Agent 1 `transformation_steps`
- no explicit target job catalog
- empty migration success criteria
- operational requirements are empty
- traceability exists, but Agent 4 is not told how to consume it

Agent 2 should either emit Agent 4-ready canonical fields or publish a schema version/adapter contract.

### Agent 3 gaps

Agent 3 did a good job keeping unresolved architecture decisions gated, but it did not convert the broader project requirement into an explicit target selection.

Missing or weak:

- `selected_option_rank` is null even though GCP is ranked first and the project requirement is GCP-oriented
- no approved runtime/storage/orchestration binding
- volume/SLA/frequency/concurrency remain unknown
- risk register has no risks despite many open questions and missing operational data
- architecture decisions needed are present, but not enough to let Agent 4 produce a deployable plan

Agent 3 should emit either:

- an approved target stack, or
- a blocked decision state that prevents Agent 4 from producing a deployable architecture, or
- a recommended candidate stack with explicit "not approved" status and required approval actions.

## What Is Good In The Current Output

- It correctly treats the reviewed folder as pre-HITL and keeps final artifacts/build spec out of this output.
- It avoids falsely declaring GCP/Databricks/Snowflake as approved when Agent 3 left target selection unset.
- It identifies COBOL/CICS semantic preservation as central to migration success.
- It marks many unresolved platform, SLA, retention, sizing, and network choices as `HITL_REQUIRED`.
- It includes useful safety language around non-destructive foundation work, parallel validation, rollback readiness, and cutover blocking.
- Mermaid diagrams are syntactically present and cover overview plus P1-P4.

## Final Recommendation

Do not approve this draft for Agent 5 handoff.

Recommended next steps:

1. Add an upstream artifact normalization layer in Agent 4.
2. Strengthen blueprint validation so manifest job IDs must be preserved exactly.
3. Fix manifest derivation or require a manifest from Agent 1/orchestrator.
4. Update critique review to verify coverage against raw upstream evidence counts.
5. Decide whether GCP is an approved project constraint or a candidate requiring HITL.
6. Regenerate `input3_agent4_pre_hitl_check` after those fixes.

Expected score after fixes: **8.0+ / 10** if Agent 4 preserves real workload identities, consumes nested specs, and produces a concrete or explicitly candidate architecture that Agent 5 can turn into code.
