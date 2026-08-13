# Agent 4 Developer Runbook: Orchestrator Endpoints Through Agent 4

This runbook is for the Agent 4 developer to manually verify the high-level orchestrator flow from Agent 1 through Agent 4 using Docker and the public orchestrator API.

Current branch for this integration:

```text
integration/agent4-orchestrator
```

Current runtime path:

```text
agent_1
-> agent_2
-> human_gateway
-> agent_3
-> macro_review_gateway review_phase=FUTURE_STATE
-> agent_4
-> agent_4_review
-> macro_review_gateway review_phase=ARCHITECTURE
```

Agent 5 is not part of this runbook. Stop after the architecture macro review opens, or use architecture rework to verify Agent 4 versioning.

## 1. Start Docker

From the repository root:

```powershell
cd C:\Users\drgn\Product\ETL_Migration_Intelligence_System
docker compose up -d --build
docker compose ps
```

Expected services:

```text
mmis-api       0.0.0.0:8000->8000/tcp
mmis-phoenix   0.0.0.0:6006->6006/tcp
```

Useful URLs:

```text
Swagger: http://localhost:8000/docs
Phoenix: http://localhost:6006
```

If the API was already running after code changes:

```powershell
docker compose restart mmis-api
```

## 2. Start A Fresh ETL Run

Use a fresh run id every time, otherwise previous workspace state may affect results.

Endpoint:

```text
POST /pipeline/start
```

Payload for ETL sample:

```json
{
  "run_id": "etl-repo-005-agent4-dev-test-01",
  "target_config": {
    "pipeline_name": "informatica_sample",
    "source_system": "Informatica",
    "source": {
      "type": "github",
      "repo_url": "https://github.com/HassanHosny2001/ETL-Informatica.git",
      "branch": "main",
      "include_globs": ["**/*.xml"],
      "exclude_globs": ["**/*.csv", "**/data/**"]
    }
  }
}
```

Optional COBOL sample:

```json
{
  "run_id": "COBOL-repo-005-agent4-dev-test-01",
  "target_config": {
    "pipeline_name": "COBOL-Modernization_sample",
    "source_system": "COBOL-Modernization",
    "source": {
      "type": "github",
      "repo_url": "https://github.com/openmainframeproject-internship/COBOL-Modernization.git",
      "branch": "master"
    }
  }
}
```

Expected behavior:

```text
/pipeline/start runs Agent 1 and Agent 2, then pauses at human_gateway.
```

Expected response shape:

```json
{
  "run_id": "etl-repo-005-agent4-dev-test-01",
  "status": "PENDING_REVIEW",
  "entry_node": "agent_1",
  "workspace_path": "workspace/etl-repo-005-agent4-dev-test-01",
  "state_path": "workspace/etl-repo-005-agent4-dev-test-01/state.json"
}
```

## 3. Check Pipeline Status

Endpoint:

```text
GET /pipeline/{run_id}/status
```

Example:

```text
GET /pipeline/etl-repo-005-agent4-dev-test-01/status
```

Check these fields:

```text
status = PENDING_REVIEW
artifact_refs.analysis_report_ref is not null
artifact_refs.technical_spec_ref is not null
artifact_refs.functional_spec_ref is not null
artifact_refs.metadata_sidecar_ref is not null
errors = []
```

Agent 2 first version refs normally look like:

```text
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v1/technical_spec_v1.md
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v1/functional_spec_v1.md
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v1/metadata_sidecar.json
```

## 4. Check Current HITL Gate

Endpoint:

```text
GET /pipeline/{run_id}/hitl/current
```

Expected first pending gate:

```text
gate_id = human_gateway
review_phase = null
review_scope includes agent_1 and agent_2
review_artifacts includes Agent 1 analysis and Agent 2 specs
allowed_decisions includes APPROVE, REWORK, REJECT, ESCALATE
```

The frontend and reviewers should always use this endpoint to discover:

```text
current gate_id
review artifacts
allowed decisions
allowed feedback impacts
open_questions
latest_rework_instruction
```

## 5A. Approve Agent 2 And Continue To Agent 3

Endpoint:

```text
POST /pipeline/{run_id}/hitl/human_gateway/decision
```

Payload:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "agent4-dev",
  "notes": "Agent 1 analysis and Agent 2 documentation are approved for future-state analysis."
}
```

Expected response:

```text
status = PASSED
next_node = agent_3
resume_required = true
next_action = call_resume
```

Then call:

```text
POST /pipeline/{run_id}/resume
```

Expected behavior:

```text
Agent 3 runs and pauses at macro_review_gateway with review_phase=FUTURE_STATE.
```

## 5B. Optional Agent 2 Rework Test

Use this if you want to verify versioned rework before Agent 3.

Endpoint:

```text
POST /pipeline/{run_id}/hitl/human_gateway/decision
```

Payload:

```json
{
  "decision_type": "REWORK",
  "reviewer": "agent4-dev",
  "feedback_impact": "DOCUMENTATION",
  "notes": "Functional and technical specs need a corrected version before future-state analysis.",
  "amendments": [
    {
      "artifact_ref": "workspace/etl-repo-005-agent4-dev-test-01/output/docs/document_code_agent/artifacts/etl-repo-005-agent4-dev-test-01/v1/functional_spec_v1.md",
      "section": "Functional specification",
      "field_path": null,
      "current_value": "Current documentation is incomplete.",
      "requested_value": "Regenerate corrected v2 technical and functional specs.",
      "comment": "Manual Agent 2 rework test."
    }
  ]
}
```

Expected response:

```text
target_agent = agent_2
next_node = agent_2
resume_required = true
```

Then call:

```text
POST /pipeline/{run_id}/resume
```

After resume, check:

```text
GET /pipeline/{run_id}/status
```

Expected latest refs:

```text
technical_spec_ref -> .../document_code_agent/artifacts/{run_id}/v2/technical_spec_v2.md
functional_spec_ref -> .../document_code_agent/artifacts/{run_id}/v2/functional_spec_v2.md
metadata_sidecar_ref -> .../document_code_agent/artifacts/{run_id}/v2/metadata_sidecar.json
```

Then approve `human_gateway` and resume to Agent 3.

## 6. Review Agent 3 Future State

After resuming to Agent 3, call:

```text
GET /pipeline/{run_id}/hitl/current
```

Expected gate:

```text
gate_id = macro_review_gateway
review_phase = FUTURE_STATE
review_scope includes agent_1, agent_2, agent_3
review_artifacts includes future_state_brief
feedback_impacts includes SOURCE_ANALYSIS, DOCUMENTATION, FUTURE_STATE
```

Open questions may be present here. They are generated by the system when artifacts contain ambiguities that should be clarified before downstream architecture work.

Important: there is no separate open-question answer endpoint. Answer open questions through the normal HITL decision payload.

Example `open_questions` item from `GET /hitl/current`:

```json
{
  "question_id": "agent_3_example_question_id",
  "question": "What value should Architecture use for peak-day sizing basis?",
  "source_agent": "agent_3",
  "status": "OPEN",
  "review_phase": "FUTURE_STATE",
  "blocking": true
}
```

## 7A. Approve Agent 3 And Answer Open Questions

Use the real `question_id` values from `GET /hitl/current`.

Endpoint:

```text
POST /pipeline/{run_id}/hitl/macro_review_gateway/decision
```

Payload with open-question answers:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "agent4-dev",
  "notes": "Future-state brief approved after clarifying open questions.",
  "open_question_answers": [
    {
      "question_id": "agent_3_example_question_id",
      "answer": "Use conservative migration sizing assumptions and surface remaining uncertainty in Agent 4 architecture artifacts.",
      "status": "ANSWERED",
      "notes": "Answered during Agent 3 future-state review."
    }
  ]
}
```

Expected response:

```text
next_node = agent_4
resume_required = true
```

Then call:

```text
POST /pipeline/{run_id}/resume
```

Expected behavior:

```text
Agent 4 runs until its internal draft review gate: agent_4_review.
```

## 7B. Optional Agent 3 Rework Test

Payload:

```json
{
  "decision_type": "REWORK",
  "reviewer": "agent4-dev",
  "feedback_impact": "FUTURE_STATE",
  "notes": "Future-state assumptions need correction before Agent 4 consumes them.",
  "open_question_answers": [
    {
      "question_id": "agent_3_example_question_id",
      "answer": "Use conservative migration sizing assumptions and document remaining risk.",
      "status": "ANSWERED",
      "notes": "Answered during rework request."
    }
  ],
  "amendments": [
    {
      "artifact_ref": "workspace/etl-repo-005-agent4-dev-test-01/output/docs/business_analysis_agent/artifacts/etl-repo-005-agent4-dev-test-01/v1/etl-repo-005-agent4-dev-test-01_future_state_brief.json",
      "section": "Future-state assumptions",
      "field_path": null,
      "current_value": "Future-state assumptions are incomplete.",
      "requested_value": "Regenerate corrected v2 future-state artifacts using answered open questions.",
      "comment": "Manual Agent 3 rework test."
    }
  ]
}
```

Expected after resume:

```text
future_state_brief_ref -> .../business_analysis_agent/artifacts/{run_id}/v2/{run_id}_future_state_brief.json
```

Then approve `macro_review_gateway` with `review_phase=FUTURE_STATE` and resume to Agent 4.

## 8. Review Agent 4 Internal Draft Gate

After Agent 4 first resume, call:

```text
GET /pipeline/{run_id}/hitl/current
```

Expected gate:

```text
gate_id = agent_4_review
review_phase = ARCHITECTURE
review_scope includes agent_4
review_artifacts includes migration_plan_draft.md and review_manifest.json
```

Agent 4 draft artifacts are versioned under:

```text
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/
```

Expected draft files:

```text
migration_plan_draft.md
migration_plan_draft_iter_00.md
review_manifest.json
review_manifest_iter_00.json
architecture_reasoning.md
migration_blueprint.json
build_spec_draft.json
```

SQLite checkpoint:

```text
workspace/{run_id}/state/agent_4_checkpoint.sqlite
```

This checkpoint is required for Agent 4 internal HITL resume.

## 9A. Approve Agent 4 Draft

Endpoint:

```text
POST /pipeline/{run_id}/hitl/agent_4_review/decision
```

Payload:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "agent4-dev",
  "notes": "Agent 4 draft architecture is approved for final artifact generation."
}
```

Expected response:

```text
next_node = agent_4
resume_required = true
```

Then call:

```text
POST /pipeline/{run_id}/resume
```

Expected behavior:

```text
Agent 4 resumes from SQLite checkpoint, writes final architecture artifacts, then pauses at macro_review_gateway with review_phase=ARCHITECTURE.
```

Expected final refs in status:

```text
adrs_ref
architecture_diagram_ref
diagram_ref
migration_plan_ref
build_spec_ref
final_artifacts_ref
```

Expected final path shape:

```text
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/final/
```

Expected final files:

```text
architecture_decision_records.md
architecture_diagram.mmd
build_spec.json
diagrams.json
final_artifacts_manifest.json
migration_blueprint.json
migration_plan.md
```

## 9B. Optional Agent 4 Draft Rework Test

Use this to verify Agent 4 internal HITL regeneration before final artifacts are produced.

Endpoint:

```text
POST /pipeline/{run_id}/hitl/agent_4_review/decision
```

Payload:

```json
{
  "decision_type": "REWORK",
  "reviewer": "agent4-dev",
  "feedback_impact": "ARCHITECTURE",
  "notes": "Agent 4 draft is not correct. Improve topology, checkpointing, rollback, reconciliation, and cutover safety.",
  "amendments": [
    {
      "artifact_ref": "workspace/etl-repo-005-agent4-dev-test-01/output/docs/architecture_agent/artifacts/etl-repo-005-agent4-dev-test-01/v1/migration_plan_draft.md",
      "section": "Agent 4 draft architecture",
      "field_path": null,
      "current_value": "Draft lacks enough rollback and validation detail.",
      "requested_value": "Regenerate the Agent 4 draft in the same v1 folder before final architecture artifacts are produced.",
      "comment": "Manual Agent 4 internal rework test."
    }
  ]
}
```

Expected response:

```text
target_agent = agent_4
next_node = agent_4
resume_required = true
```

Then call:

```text
POST /pipeline/{run_id}/resume
```

Expected behavior:

```text
Agent 4 regenerates draft artifacts in the same version folder.
agent_4_review opens again.
```

Expected version behavior:

```text
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/migration_plan_draft_iter_00.md
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/migration_plan_draft_iter_01.md
```

Internal Agent 4 rework must not create a new run id or a new project folder.

After reviewing the regenerated draft, approve `agent_4_review` and resume Agent 4.

## 10. Review Architecture Macro Gate

After Agent 4 finalization, call:

```text
GET /pipeline/{run_id}/hitl/current
```

Expected gate:

```text
gate_id = macro_review_gateway
review_phase = ARCHITECTURE
review_scope includes agent_1, agent_2, agent_3, agent_4
review_artifacts includes Agent 4 final refs
feedback_impacts includes SOURCE_ANALYSIS, DOCUMENTATION, FUTURE_STATE, ARCHITECTURE
```

At this point Agent 4 is complete for the current version.

## 11. Optional Architecture Macro Rework Test

This verifies that high-level architecture review routes back to Agent 4 and creates the next Agent 4 version in the same run.

Endpoint:

```text
POST /pipeline/{run_id}/hitl/macro_review_gateway/decision
```

Payload:

```json
{
  "decision_type": "REWORK",
  "reviewer": "agent4-dev",
  "feedback_impact": "ARCHITECTURE",
  "notes": "Architecture package is not correct for Agent 5 yet. Route back to Agent 4.",
  "amendments": [
    {
      "artifact_ref": "workspace/etl-repo-005-agent4-dev-test-01/output/docs/architecture_agent/artifacts/etl-repo-005-agent4-dev-test-01/v1/final/migration_plan.md",
      "section": "Architecture package",
      "field_path": null,
      "current_value": "Architecture package needs additional Agent 5 handoff clarity.",
      "requested_value": "Regenerate Agent 4 as v2 and update latest final refs before Agent 5 consumes build_spec.json.",
      "comment": "Manual architecture macro rework test."
    }
  ]
}
```

Expected response:

```text
target_agent = agent_4
next_node = agent_4
resume_required = true
```

Then call:

```text
POST /pipeline/{run_id}/resume
```

Expected version behavior:

```text
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v2/
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v2/final/
```

Expected latest state refs after resume:

```text
migration_plan_ref -> .../architecture_agent/artifacts/{run_id}/v2/final/migration_plan.md
build_spec_ref -> .../architecture_agent/artifacts/{run_id}/v2/final/build_spec.json
final_artifacts_ref -> .../architecture_agent/artifacts/{run_id}/v2/final/final_artifacts_manifest.json
```

## 12. Feedback Classifier Endpoint

This endpoint is optional helper logic for frontends or reviewers. It does not apply a decision by itself.

Endpoint:

```text
POST /pipeline/{run_id}/hitl/classify-feedback
```

Payload:

```json
{
  "feedback": "The architecture package needs better rollback, checkpointing, and diagram clarity."
}
```

Expected response:

```text
suggested_decision_type = REWORK
suggested_feedback_impact = ARCHITECTURE
suggested_target_agent = agent_4
```

Use the returned suggestion to pre-fill the real decision payload, then submit through:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

## 13. Automated E2E Script

The automation script drives the full COBOL flow through Agent 4, including:

```text
Agent 2 rework -> v2
Agent 3 open-question answers -> Agent 3 rework -> v2
Agent 4 internal draft rework -> same v1 with iter_00 and iter_01
Agent 4 final approval -> v1/final refs
Architecture macro rework routing -> agent_4
```

Run it from the host after Docker is up:

```powershell
docker compose run --rm -e BASE_URL=http://mmis-api:8000 mmis-api bash scripts/e2e_cobol_hitl_matrix.sh
```

Expected final line:

```text
Versioned COBOL HITL flow passed for RUN_ID=...
```

The script stores response logs under `/tmp` inside the one-off container. For manual debugging, use Swagger and `/pipeline/{run_id}/status` for persisted state.

## 14. Useful Manual Checks

Check clean docs root:

```powershell
Get-ChildItem workspace\{run_id}\output\docs
```

Expected top-level folders only:

```text
architecture_agent
business_analysis_agent
document_code_agent
json
manifest
readme
```

Agent 4 draft/final files should not be scattered directly under `output/docs`.

Check Agent 4 version folders:

```powershell
Get-ChildItem workspace\{run_id}\output\docs\architecture_agent\artifacts\{run_id}
```

Expected after first Agent 4 pass:

```text
v1
```

Expected after architecture macro rework:

```text
v1
v2
```

Check SQLite checkpoint:

```powershell
Get-ChildItem workspace\{run_id}\state\agent_4_checkpoint.sqlite
```

Check final refs:

```powershell
Select-String -Path workspace\{run_id}\state.json -Pattern "migration_plan_ref|build_spec_ref|final_artifacts_ref|errors"
```

Expected:

```text
errors = []
migration_plan_ref points to latest architecture_agent/.../vN/final/migration_plan.md
build_spec_ref points to latest architecture_agent/.../vN/final/build_spec.json
final_artifacts_ref points to latest architecture_agent/.../vN/final/final_artifacts_manifest.json
```

## 15. Current Integration Rules Agent 4 Must Preserve

Agent 4 should read upstream refs from `MMISGlobalState`:

```text
analysis_report_ref
technical_spec_ref / functional_spec_ref or tech_function_spec_ref
future_state_brief_ref
metadata_sidecar_ref optional
target_config optional
rework_instruction optional
```

Agent 4 may update only its owned handoff refs:

```text
adrs_ref
architecture_diagram_ref
diagram_ref
migration_plan_ref
build_spec_ref
final_artifacts_ref
```

Agent 4 must not mutate protected orchestration fields directly:

```text
status
gates
errors
pipeline_run_history
entry_agent
stop_after_agent
```

The high-level orchestrator owns routing, state persistence, protected state validation, and macro HITL gates.

## 16. Done Criteria For Agent 4 Integration

Agent 4 is considered integrated when all are true:

```text
/pipeline/start reaches human_gateway after Agent 2.
human_gateway APPROVE + /resume reaches Agent 3.
macro_review_gateway FUTURE_STATE APPROVE + /resume reaches Agent 4.
Agent 4 pauses at agent_4_review with SQLite checkpoint.
agent_4_review REWORK + /resume regenerates draft in same vN.
agent_4_review APPROVE + /resume writes final architecture refs.
macro_review_gateway ARCHITECTURE opens with Agent 4 final review artifacts.
Architecture REWORK routes back to agent_4 and creates next Agent 4 version in the same run.
state.errors remains empty in a fresh successful run.
workspace/ is not committed to git.
```