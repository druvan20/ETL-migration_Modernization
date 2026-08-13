# Agent 1 to Agent 4 Manual E2E Test Guide

This guide is for developers who need to manually verify the high-level orchestrator flow through Agent 1, Agent 2, Agent 3, Agent 4, open questions, HITL decisions, rework, reject, versioning, and final Agent 4 architecture outputs.

Do not commit anything under `workspace/`.

## Current Scope

The verified flow is:

```text
Agent 1 analyse_code_agent
  -> Agent 2 document_code_agent
  -> human_gateway
  -> Agent 3 business_analysis_agent
  -> macro_review_gateway FUTURE_STATE
  -> Agent 4 architecture_agent
  -> agent_4_review
  -> Agent 4 final artifacts
  -> macro_review_gateway ARCHITECTURE
```

Agent 5 is intentionally not invoked in this guide.

## Start Docker

Run from repo root:

```powershell
cd C:\Users\drgn\Product\ETL_Migration_Intelligence_System
docker compose up -d --build
docker compose ps
```

Swagger:

```text
http://localhost:8000/docs
```

Phoenix, when enabled:

```text
http://localhost:6006
```

## Test Run Id

Use a fresh `run_id` every time:

```text
COBOL-repo-005-manual-agent1-agent4-01
```

If you rerun the same `run_id`, old workspace artifacts may affect version checks.

## 1. Start Pipeline

Endpoint:

```text
POST /pipeline/start
```

Body:

```json
{
  "run_id": "COBOL-repo-005-manual-agent1-agent4-01",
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

Expected:

```text
status = PENDING_REVIEW
gate_id = human_gateway
```

This runs Agent 1 and Agent 2 before pausing.

## 2. Check Status

Endpoint:

```text
GET /pipeline/{run_id}/status
```

Example:

```text
GET /pipeline/COBOL-repo-005-manual-agent1-agent4-01/status
```

Expected artifact refs:

```text
analysis_report_ref
manifest_ref
technical_spec_ref
functional_spec_ref
metadata_sidecar_ref
tech_function_spec_ref
```

Expected:

```text
errors = []
status = PENDING_REVIEW
```

## 3. Get Current HITL Gate and Open Questions

Endpoint:

```text
GET /pipeline/{run_id}/hitl/current
```

Expected:

```text
pending = true
gate_id = human_gateway
review_scope includes agent_1 and agent_2
review_artifacts includes Agent 1 and Agent 2 artifacts
open_questions may contain grouped ambiguity questions
```

Open questions are generated from artifacts and grouped by ambiguity theme. They are not supposed to be a fixed hardcoded count.

## 4. Optional: Classify Feedback for Agent 2 Rework

Endpoint:

```text
POST /pipeline/{run_id}/hitl/classify-feedback
```

Body:

```json
{
  "feedback": "The functional specification is not correct and documentation needs changes."
}
```

Expected:

```text
suggested_feedback_impact = DOCUMENTATION
target_agent = agent_2
```

This endpoint is helper logic for frontend UX. The actual routing happens when you submit the HITL decision.

## 5. Rework Agent 2 From Human Gateway

Endpoint:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

Use:

```text
gate_id = human_gateway
```

Body:

```json
{
  "decision_type": "REWORK",
  "reviewer": "drgn",
  "feedback_impact": "DOCUMENTATION",
  "notes": "Agent 2 specs are not correct. Use answered open questions and regenerate technical and functional documentation as v2.",
  "open_question_answers": [
    {
      "question_id": "PASTE_QUESTION_ID_FROM_HITL_CURRENT",
      "answer": "Use conservative COBOL modernization assumptions, preserve source-backed behavior, and carry unresolved risks into the next review gate.",
      "status": "ANSWERED",
      "notes": "Manual reviewer answer."
    }
  ],
  "amendments": [
    {
      "artifact_ref": "workspace/COBOL-repo-005-manual-agent1-agent4-01/output/docs/document_code_agent/artifacts/COBOL-repo-005-manual-agent1-agent4-01/v1/functional_spec_v1.md",
      "section": "Functional specification",
      "field_path": "functional_specification",
      "current_value": "Current artifact version is not acceptable.",
      "requested_value": "Create corrected v2 documentation artifacts and update global state refs to v2.",
      "comment": "Manual E2E Agent 2 rework test."
    }
  ]
}
```

Important:

- Replace `PASTE_QUESTION_ID_FROM_HITL_CURRENT` with real question ids.
- You may include all open question answers from `/hitl/current`.
- If there are no open questions, send `"open_question_answers": []`.

Expected:

```text
decision = REWORK
target_agent = agent_2
next_node = agent_2
resume_required = true
```

## 6. Resume Agent 2 Rework

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Expected:

```text
status = PENDING_REVIEW
gate_id = human_gateway
technical_spec_ref points to /v2/technical_spec_v2.md
functional_spec_ref points to /v2/functional_spec_v2.md
metadata_sidecar_ref points to /v2/metadata_sidecar.json
```

After rework, open questions may be empty. That is valid if earlier questions were answered and no new ambiguity remains.

## 7. Approve Agent 1 and Agent 2 Outputs

Endpoint:

```text
POST /pipeline/{run_id}/hitl/human_gateway/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Agent 1 and Agent 2 v2 outputs are approved after open-question review.",
  "open_question_answers": []
}
```

Expected:

```text
decision = APPROVE
next_node = agent_3
resume_required = true
```

## 8. Resume Agent 3

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Expected:

```text
status = PENDING_REVIEW
gate_id = macro_review_gateway
review_phase = FUTURE_STATE
future_state_brief_ref is populated
```

## 9. Get Future-State HITL and Open Questions

Endpoint:

```text
GET /pipeline/{run_id}/hitl/current
```

Expected:

```text
gate_id = macro_review_gateway
review_phase = FUTURE_STATE
review_scope includes agent_1, agent_2, agent_3
review_artifacts includes Future-State Brief
open_questions may contain grouped Agent 3 ambiguity questions
```

## 10. Optional: Validate Bad Open Question Handling

Endpoint:

```text
POST /pipeline/{run_id}/hitl/macro_review_gateway/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Bad open-question id should fail.",
  "open_question_answers": [
    {
      "question_id": "does-not-exist",
      "answer": "bad",
      "status": "ANSWERED"
    }
  ]
}
```

Expected:

```text
HTTP 404
```

## 11. Rework Agent 3 Future-State Design

Endpoint:

```text
POST /pipeline/{run_id}/hitl/macro_review_gateway/decision
```

Body:

```json
{
  "decision_type": "REWORK",
  "reviewer": "drgn",
  "feedback_impact": "FUTURE_STATE",
  "notes": "Future-state brief is not correct. Use open-question answers and regenerate as v2.",
  "open_question_answers": [
    {
      "question_id": "PASTE_AGENT3_QUESTION_ID_FROM_HITL_CURRENT",
      "answer": "Use GCP target assumptions with conservative sizing and keep unresolved risks visible for architecture review.",
      "status": "ANSWERED",
      "notes": "Manual reviewer answer."
    }
  ],
  "amendments": [
    {
      "artifact_ref": "workspace/COBOL-repo-005-manual-agent1-agent4-01/output/docs/business_analysis_agent/artifacts/COBOL-repo-005-manual-agent1-agent4-01/v1/COBOL-repo-005-manual-agent1-agent4-01_future_state_brief.json",
      "section": "Future-state assumptions",
      "field_path": "future_state_assumptions",
      "current_value": "Current future-state assumptions are not acceptable.",
      "requested_value": "Create corrected v2 future-state artifacts and update future_state_brief_ref to v2.",
      "comment": "Manual E2E Agent 3 rework test."
    }
  ]
}
```

Expected:

```text
target_agent = agent_3
next_node = agent_3
resume_required = true
```

## 12. Resume Agent 3 Rework

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Expected:

```text
gate_id = macro_review_gateway
review_phase = FUTURE_STATE
future_state_brief_ref points to /v2/
```

## 13. Approve Future-State for Agent 4

Endpoint:

```text
POST /pipeline/{run_id}/hitl/macro_review_gateway/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Agent 3 v2 future-state brief is approved for architecture generation.",
  "open_question_answers": []
}
```

Expected:

```text
next_node = agent_4
resume_required = true
```

## 14. Resume Agent 4 Draft Generation

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Expected:

```text
status = PENDING_REVIEW
gate_id = agent_4_review
review_phase = ARCHITECTURE
```

Expected files:

```text
workspace/{run_id}/state/agent_4_checkpoint.sqlite
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/migration_plan_draft.md
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v1/review_manifest.json
```

## 15. Reject Agent 4 Internal Draft and Redraft as v2

Endpoint:

```text
POST /pipeline/{run_id}/hitl/agent_4_review/decision
```

Body:

```json
{
  "decision_type": "REJECT",
  "reviewer": "drgn",
  "feedback_impact": "ARCHITECTURE",
  "notes": "Reject this draft version and regenerate env topology and phased topology only.",
  "open_question_answers": [],
  "amendments": [
    {
      "artifact_ref": "workspace/COBOL-repo-005-manual-agent1-agent4-01/output/docs/architecture_agent/artifacts/COBOL-repo-005-manual-agent1-agent4-01/v1/env_topology_fragment.md",
      "section": "Env topology",
      "field_path": "env_topology_fragment",
      "current_value": "Environment topology is incomplete.",
      "requested_value": "Clarify networking, runtime environment topology, deployment boundaries, and COBOL modernization operational assumptions.",
      "comment": "Manual E2E Agent 4 reject test."
    },
    {
      "artifact_ref": "workspace/COBOL-repo-005-manual-agent1-agent4-01/output/docs/architecture_agent/artifacts/COBOL-repo-005-manual-agent1-agent4-01/v1/phased_plan_fragment.md",
      "section": "Phased topology",
      "field_path": "phased_topology",
      "current_value": "Phased migration topology is incomplete.",
      "requested_value": "Clarify phased migration sequencing, cutover dependencies, validation checkpoints, and rollback order.",
      "comment": "Manual E2E Agent 4 reject test."
    }
  ]
}
```

Expected:

```text
decision = REJECT
gate_status = REWORK_REQUESTED
target_agent = agent_4
next_node = agent_4
resume_required = true
```

Reject does not fail the whole pipeline. It is treated as a versioned redraft request for the affected agent.

## 16. Resume Agent 4 Redraft

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Expected:

```text
status = PENDING_REVIEW
gate_id = agent_4_review
review_phase = ARCHITECTURE
review_artifacts point to /v2/
latest_rework_instruction contains the reviewer rejection rationale
```

Expected files:

```text
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v2/migration_plan_draft_iter_01.md
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v2/review_manifest_iter_01.json
```

The `review_manifest_iter_01.json` should show affected sections like:

```text
env_topology
phased_plan
```

## 17. Approve Agent 4 v2 Internal Draft

Endpoint:

```text
POST /pipeline/{run_id}/hitl/agent_4_review/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Agent 4 v2 draft is approved for final architecture artifacts.",
  "open_question_answers": []
}
```

Expected:

```text
next_node = agent_4
resume_required = true
```

## 18. Resume Agent 4 Final Artifact Generation

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Expected:

```text
status = PENDING_REVIEW
gate_id = macro_review_gateway
review_phase = ARCHITECTURE
```

Expected final artifact refs:

```text
adrs_ref
architecture_diagram_ref
diagram_ref
migration_plan_ref
build_spec_ref
final_artifacts_ref
```

Expected paths:

```text
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v2/final/final_artifacts_manifest.json
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v2/final/build_spec.json
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v2/final/migration_plan.md
workspace/{run_id}/output/docs/architecture_agent/artifacts/{run_id}/v2/final/architecture_diagram.md
```

This is the expected stopping point before Agent 5 integration.

## 19. Optional: Rework Architecture Macro Gate

Use this only if you want to verify that the final architecture package can route back to Agent 4 before Agent 5.

Endpoint:

```text
POST /pipeline/{run_id}/hitl/macro_review_gateway/decision
```

Body:

```json
{
  "decision_type": "REWORK",
  "reviewer": "drgn",
  "feedback_impact": "ARCHITECTURE",
  "notes": "Architecture package is not ready for Agent 5. Route back to Agent 4 for another version.",
  "open_question_answers": [],
  "amendments": [
    {
      "artifact_ref": "workspace/COBOL-repo-005-manual-agent1-agent4-01/output/docs/architecture_agent/artifacts/COBOL-repo-005-manual-agent1-agent4-01/v2/final/migration_plan.md",
      "section": "Architecture package",
      "field_path": "architecture_package",
      "current_value": "Latest architecture package is not acceptable.",
      "requested_value": "Revise the latest architecture package before Agent 5 consumes build_spec.json.",
      "comment": "Manual E2E architecture macro rework test."
    }
  ]
}
```

Expected:

```text
target_agent = agent_4
next_node = agent_4
resume_required = true
```

## Docker Logs

Follow backend logs:

```powershell
docker compose logs -f mmis-api
```

Recent backend logs:

```powershell
docker compose logs --tail 200 mmis-api
```

Container memory snapshot:

```powershell
docker stats --no-stream
```

## Automated Reference

The manual flow above is covered by:

```powershell
docker compose exec -T mmis-api bash -lc "RUN_ID=COBOL-repo-005-agent1-agent4-e2e-manual-ref LOG_DIR=workspace/_e2e_logs/COBOL-repo-005-agent1-agent4-e2e-manual-ref scripts/e2e_cobol_hitl_matrix.sh"
```

Expected:

```text
COBOL Agent 1 -> Agent 4 E2E matrix passed
exit code 0
```

## Success Criteria

The manual test is successful when:

```text
Agent 1 and Agent 2 run from /pipeline/start
human_gateway opens
Agent 2 rework creates v2 docs
Agent 3 runs after human approval
macro_review_gateway FUTURE_STATE opens
Agent 3 rework creates v2 future-state artifacts
Agent 4 draft runs after future-state approval
agent_4_review opens
Agent 4 reject creates v2 redraft artifacts
Agent 4 approval creates v2/final artifacts
macro_review_gateway ARCHITECTURE opens
status.errors is []
workspace files are not committed
```
