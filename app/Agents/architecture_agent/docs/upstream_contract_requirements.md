# Agent 4 Upstream Contract Requirements

Agent 4 needs stable, source-backed fields from Agents 1-3. Fields can be
provided directly or through the canonical normalizer, but upstream producers
should converge on these names.

## Agent 1 Required Fields

- `pipeline_id`: stable migration scope ID.
- `pipeline_name`: display name for review artifacts.
- `legacy_sources[]`: source inventory with `file_path`, `language`, and `parser_used`.
- `transformation_steps[]`: source-backed transformation rows with `step_id`, source refs, operation type, and evidence.
- `execution_metadata.orchestration_metadata.workflows[]`: preferred workflow/job boundaries when available.
- `workflow_session_metadata`: session or workflow metadata when orchestration metadata is unavailable.

Optional but recommended:

- `source_inventory[]`: classified source file inventory.
- `column_lineage[]` or `data_lineage[]`: lineage rows.
- `business_rules[]`: source-backed business rule candidates.
- `operational_profile`: schedules, volumes, runtime, and SLA evidence.
- `target_context`: project-level target assumptions.
- `open_questions[]`: unresolved source-analysis questions.

## Agent 2 Required Fields

- `technical_spec.schema_definitions[]`: schema/table definitions.
- `technical_spec.lineage[]`: column-level lineage rows.
- `technical_spec.pseudocode[]`: pseudocode or transformation steps with `step_id`.
- `traceability_matrix[]`: technical traceability rows.
- `functional_spec.constraints[]`: business constraints.
- `business_rules[]`: approved or candidate business rules.
- `source_inventory[]`: source inventory copied or enriched from Agent 1.

Optional but recommended:

- `pipeline_technical_mapping[]`: canonical target job catalog with `pipeline_id`, `target_jobs[]`, `job_id`, `target_component`, and `target_outputs`.
- `transformation_step_catalog[]`: normalized transformation step catalog.
- `known_data_quality_issues[]` or `technical_spec.dq_issues[]`.
- `technical_spec.error_patterns[]`.
- `global_acceptance_criteria[]` or capability-level `acceptance_criteria[]`.

## Agent 3 Required Fields

- `target_options_ranked.options[]`: ranked target candidates with `rank`, `option_name`, `platform_family`, `services`, `constraints`, and evidence refs.
- `target_options_ranked.selected_option_rank`: set only when approved; leave null for candidate-only recommendations.
- `target_platform` or `target_stack`: set only when directly approved.
- `pattern_classification`: migration pattern classifications and redesign candidates.
- `recommended_architecture_inputs.architecture_decisions_needed[]`: decisions Agent 4 must surface.

Optional but recommended:

- `workload_profile`: workload size/frequency/SLA context.
- `sizing_cost_assumptions`: sizing assumptions and gaps.
- `risk_redesign_register`: risks, mitigations, and redesign drivers.
- `open_questions_for_sme[]`: HITL-gated questions.

## HITL-Gated Values

If a target platform, service binding, runtime, sizing, SLA, concurrency, or
timezone is a recommendation rather than an approval, emit it as candidate
evidence and keep the approval field null. Agent 4 will label candidate
architecture as `NOT APPROVED` or `HITL_REQUIRED`.
