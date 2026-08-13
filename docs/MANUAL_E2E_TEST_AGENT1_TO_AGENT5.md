# Manual E2E Test: Agent 1 To Agent 5

## Goal

Use Docker and the orchestrator API to manually verify the full MMIS flow:

```text
Agent 1 -> Agent 2 -> human_gateway -> Agent 3 -> macro_review_gateway(FUTURE_STATE)
-> Agent 4 -> agent_4_review -> macro_review_gateway(ARCHITECTURE)
-> Agent 5 -> macro_review_gateway(IMPLEMENTATION) -> completed
```

This guide is the manual Swagger/API companion to:

```text
scripts/e2e_agent1_to_agent5.sh
```

Do not add generated `workspace/` files to git.

## 1. Start The Stack

Run from the repository root:

```powershell
cd C:\Users\drgn\Product\ETL_Migration_Intelligence_System
docker compose up -d --build
docker compose ps
```

Open:

```text
Swagger: http://localhost:8000/docs
Phoenix: http://localhost:6006
```

Optional logs:

```powershell
docker compose logs -f mmis-api
```

Optional memory check:

```powershell
docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.CPUPerc}}"
```

## 2. Endpoint Order

Use this same endpoint order at every gate:

```text
POST /pipeline/start
GET  /pipeline/{run_id}/status
GET  /pipeline/{run_id}/hitl/current
POST /pipeline/{run_id}/hitl/classify-feedback
POST /pipeline/{run_id}/hitl/{gate_id}/decision
POST /pipeline/{run_id}/resume
```

Open questions are answered inside the `POST /pipeline/{run_id}/hitl/{gate_id}/decision` body. There is no separate open-question answer endpoint. Always copy real `question_id` values from the latest `GET /pipeline/{run_id}/hitl/current` response.

For this full manual test, use these fixed path values unless the step says otherwise:

```text
run_id = COBOL-repo-005-agent1-agent5-manual
human gateway gate_id = human_gateway
Agent 4 internal gate_id = agent_4_review
macro review gate_id = macro_review_gateway
```

For `GET` endpoints and `POST /pipeline/{run_id}/resume`, Swagger request body is empty.

After every `POST /pipeline/{run_id}/resume`, immediately verify with:

```text
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/status
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/current
```

Expected after intermediate resumes:

```text
status = PENDING_REVIEW
pending = true
errors = []
```

Expected after the final Agent 5 approval resume:

```text
status = COMPLETED
pending = false
errors = []
```

## Open Question Copy/Paste Workflow

At every HITL gate, first call:

```text
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/current
```

If `open_questions` is empty, use this in the decision body:

```json
"open_question_answers": []
```

If `open_questions` has items, copy the full `open_questions` array and paste it to Codex with this prompt:

```text
Create HITL open_question_answers JSON for these MMIS open questions.

Rules:
- Return only a JSON array.
- Keep every real question_id exactly unchanged.
- Use status ANSWERED for every answer.
- Keep answers concise, source-safe, and conservative.
- If a question cannot be fully resolved, answer with the safest assumption and mention that residual risk should remain auditable.

Open questions:
<paste open_questions array here>
```

Codex should return this copy/paste shape:

```json
[
  {
    "question_id": "copy-real-question-id-1",
    "answer": "Use source-backed behavior as the source of truth. Preserve current COBOL business logic and carry any unresolved uncertainty into the next review gate.",
    "status": "ANSWERED",
    "notes": "Answered during manual Agent 1-5 E2E testing."
  },
  {
    "question_id": "copy-real-question-id-2",
    "answer": "Use conservative modernization assumptions and avoid changing semantics unless confirmed by source evidence.",
    "status": "ANSWERED",
    "notes": "Answered during manual Agent 1-5 E2E testing."
  }
]
```

Paste that array as the `open_question_answers` value in the decision request. Do not invent `question_id` values. If a stale or fake `question_id` is submitted, the API should reject the decision.

## 3. Start Full COBOL Run

Primary manual run id:

```text
COBOL-repo-005-agent1-agent5-manual
```

Endpoint:

```text
POST /pipeline/start
```

Body:

```json
{
  "run_id": "COBOL-repo-005-agent1-agent5-manual",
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
entry_node = agent_1
current gate = human_gateway
workspace_path = workspace/COBOL-repo-005-agent1-agent5-manual
```

Check status:

```text
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/status
```

Expected artifact refs:

```text
analysis_report_ref populated
manifest_ref populated
technical_spec_ref populated
functional_spec_ref populated
metadata_sidecar_ref populated
errors = []
```

Expected workspace checks:

```text
workspace/COBOL-repo-005-agent1-agent5-manual/output/context/legacy_analysis_report.json
workspace/COBOL-repo-005-agent1-agent5-manual/output/docs/document_code_agent/artifacts/COBOL-repo-005-agent1-agent5-manual/v1/
workspace/COBOL-repo-005-agent1-agent5-manual/state.json
workspace/COBOL-repo-005-agent1-agent5-manual/hitl_log.jsonl
```

## 4. Human Gateway: Agent 1 And Agent 2 Review

Endpoint:

```text
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/current
```

Expected:

```text
pending = true
gate_id = human_gateway
review_phase = null
review_scope includes agent_1 and agent_2
review_artifacts includes analysis report, manifest, technical spec, functional spec, metadata sidecar
open_questions may be present
```

If open questions are present, copy the real `question_id` values and include answers in the decision body.

Optional classification helper:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/classify-feedback
```

Body:

```json
{
  "feedback": "The functional specification is not correct and documentation needs changes."
}
```

Expected suggestion:

```text
suggested_feedback_impact = DOCUMENTATION
suggested_target_agent = agent_2
```

Submit one Agent 2 rework:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/human_gateway/decision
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
      "question_id": "replace-with-real-question-id-from-hitl-current-or-use-empty-array",
      "answer": "Use the recovered COBOL program flow and file mappings as the source of truth for regenerated documentation.",
      "status": "ANSWERED"
    }
  ],
  "amendments": [
    {
      "artifact_ref": "workspace/COBOL-repo-005-agent1-agent5-manual/output/docs/document_code_agent/artifacts/COBOL-repo-005-agent1-agent5-manual/v1/functional_spec_v1.md",
      "section": "Functional specification",
      "field_path": "functional_specification",
      "current_value": "Current v1 documentation is incomplete.",
      "requested_value": "Create corrected v2 documentation artifacts and update global state refs to v2.",
      "comment": "Manual E2E Agent 2 rework test."
    }
  ]
}
```

Expected:

```text
decision = REWORK
target_agent = agent_2
next_node = agent_2
resume_required = true
```

Resume:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume
```

Expected:

```text
status = PENDING_REVIEW
current gate = human_gateway
latest technical_spec_ref and functional_spec_ref point to v2
errors = []
```

Workspace checks:

```text
workspace/COBOL-repo-005-agent1-agent5-manual/output/docs/document_code_agent/artifacts/COBOL-repo-005-agent1-agent5-manual/v2/
```

Approve the regenerated Agent 1/2 review:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/human_gateway/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Agent 1 and Agent 2 v2 outputs are approved after grouped open-question answers.",
  "open_question_answers": []
}
```

Expected:

```text
decision = APPROVE
next_node = agent_3
resume_required = true
```

Resume:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume
```

## 5. Future-State Macro Review: Agent 3

Endpoint:

```text
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/current
```

Expected:

```text
pending = true
gate_id = macro_review_gateway
review_phase = FUTURE_STATE
review_scope includes agent_1, agent_2, agent_3
future_state_brief_ref populated
open_questions may be present
```

Optional classification helper if the reviewer wants Agent 3 rework instead of approval:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/classify-feedback
```

Body:

```json
{
  "feedback": "Future state sizing, platform, and target assumptions are not correct."
}
```

Expected suggestion:

```text
suggested_feedback_impact = FUTURE_STATE
suggested_target_agent = agent_3
```

This manual guide approves Agent 3 so the run can continue to Agent 4.

Approve future state:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/macro_review_gateway/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "feedback_impact": "FUTURE_STATE",
  "notes": "Agent 3 future-state brief is approved for architecture generation.",
  "open_question_answers": [
    {
      "question_id": "replace-with-real-question-id-from-hitl-current-or-use-empty-array",
      "answer": "Use GCP target assumptions and preserve COBOL business-rule traceability.",
      "status": "ANSWERED"
    }
  ]
}
```

Expected:

```text
decision = APPROVE
next_node = agent_4
resume_required = true
```

Resume:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume
```

## 6. Agent 4 Internal Draft Review

Endpoint:

```text
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/current
```

Expected:

```text
pending = true
gate_id = agent_4_review
review_phase = ARCHITECTURE
review_artifacts include Agent 4 draft migration plan and review manifest
open_questions may be present
```

Workspace checks:

```text
workspace/COBOL-repo-005-agent1-agent5-manual/state/agent_4_checkpoint.sqlite
workspace/COBOL-repo-005-agent1-agent5-manual/output/docs/architecture_agent/artifacts/COBOL-repo-005-agent1-agent5-manual/v1/
```

Optional classification helper before Agent 4 internal draft rework:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/classify-feedback
```

Body:

```json
{
  "feedback": "Architecture draft needs environment topology and phased topology improvement."
}
```

Expected suggestion:

```text
suggested_feedback_impact = ARCHITECTURE
suggested_target_agent = agent_4
```

Reject or rework the v1 draft once with impacted-doc rationale:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/agent_4_review/decision
```

Body:

```json
{
  "decision_type": "REJECT",
  "reviewer": "drgn",
  "feedback_impact": "ARCHITECTURE",
  "notes": "Reject this draft version. Improve environment topology and phased topology before final architecture artifacts are created.",
  "open_question_answers": [
    {
      "question_id": "replace-with-real-question-id-from-hitl-current-or-use-empty-array",
      "answer": "Separate raw, refined, and curated zones and include phased cutover milestones.",
      "status": "ANSWERED"
    }
  ],
  "amendments": [
    {
      "artifact_ref": "workspace/COBOL-repo-005-agent1-agent5-manual/output/docs/architecture_agent/artifacts/COBOL-repo-005-agent1-agent5-manual/v1/migration_plan_draft.md",
      "section": "Environment topology",
      "field_path": "env_topology",
      "current_value": "Topology is not detailed enough.",
      "requested_value": "Add clear raw/refined/curated zones, environment boundaries, and deployment assumptions.",
      "comment": "Manual E2E Agent 4 internal HITL reject test."
    },
    {
      "artifact_ref": "workspace/COBOL-repo-005-agent1-agent5-manual/output/docs/architecture_agent/artifacts/COBOL-repo-005-agent1-agent5-manual/v1/migration_plan_draft.md",
      "section": "Phased topology",
      "field_path": "phased_plan",
      "current_value": "Phasing is too vague.",
      "requested_value": "Add phased migration sequencing and validation gates before Agent 5 generation.",
      "comment": "Manual E2E Agent 4 phased-plan rework test."
    }
  ]
}
```

Expected:

```text
decision = REJECT
target_agent = agent_4
next_node = agent_4
resume_required = true
```

Resume:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume
```

Expected:

```text
status = PENDING_REVIEW
gate_id = agent_4_review
review_artifacts point to v2
latest_rework_instruction includes the reviewer rationale
```

Workspace checks:

```text
workspace/COBOL-repo-005-agent1-agent5-manual/output/docs/architecture_agent/artifacts/COBOL-repo-005-agent1-agent5-manual/v2/
```

Approve Agent 4 v2 internal draft:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/agent_4_review/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "feedback_impact": "ARCHITECTURE",
  "notes": "Agent 4 v2 draft is approved for final architecture artifacts.",
  "open_question_answers": []
}
```

Expected:

```text
decision = APPROVE
next_node = agent_4
resume_required = true
```

Resume:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume
```

Expected status/artifacts:

```text
status = PENDING_REVIEW
gate_id = macro_review_gateway
review_phase = ARCHITECTURE
adrs_ref populated
architecture_diagram_ref populated
diagram_ref populated
migration_plan_ref populated
build_spec_ref populated
final_artifacts_ref populated with Agent 4 final manifest
```

## 7. Architecture Macro Review: Approve Agent 4 For Agent 5

Endpoint:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/macro_review_gateway/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "feedback_impact": "ARCHITECTURE",
  "notes": "Agent 4 v2 architecture package is approved for Agent 5 implementation generation.",
  "open_question_answers": []
}
```

Expected:

```text
decision = APPROVE
next_node = agent_5
resume_required = true
```

Resume:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume
```

## 8. Implementation Macro Review: Agent 5

Endpoint:

```text
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/current
```

Expected:

```text
pending = true
gate_id = macro_review_gateway
review_phase = IMPLEMENTATION
review_scope includes agent_5
final_artifacts_ref = workspace/COBOL-repo-005-agent1-agent5-manual/output/manifest/agent5_manifest.json
open_questions may be present
```

Canonical Agent 5 output checks:

```text
workspace/COBOL-repo-005-agent1-agent5-manual/output/dags/
workspace/COBOL-repo-005-agent1-agent5-manual/output/pyspark/
workspace/COBOL-repo-005-agent1-agent5-manual/output/terraform/
workspace/COBOL-repo-005-agent1-agent5-manual/output/tests/
workspace/COBOL-repo-005-agent1-agent5-manual/output/context/agent5_context/
workspace/COBOL-repo-005-agent1-agent5-manual/output/manifest/agent5_manifest.json
```

Optional classification helper before Agent 5 implementation rework:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/classify-feedback
```

Body:

```json
{
  "feedback": "Generated implementation needs stronger tests, production edge cases, and deployment hardening."
}
```

Expected suggestion:

```text
suggested_feedback_impact = IMPLEMENTATION
suggested_target_agent = agent_5
```

Submit exactly one Agent 5 implementation rework:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/macro_review_gateway/decision
```

Body:

```json
{
  "decision_type": "REWORK",
  "reviewer": "drgn",
  "feedback_impact": "IMPLEMENTATION",
  "notes": "Agent 5 implementation package needs rework. Use implementation open-question answers and regenerate the latest delivery package.",
  "open_question_answers": [
    {
      "question_id": "replace-with-real-question-id-from-hitl-current-or-use-empty-array",
      "answer": "Strengthen exact business-rule tests, deployment hardening, and production edge-case handling.",
      "status": "ANSWERED"
    }
  ],
  "amendments": [
    {
      "artifact_ref": "workspace/COBOL-repo-005-agent1-agent5-manual/output/manifest/agent5_manifest.json",
      "section": "Implementation package",
      "field_path": "implementation_package",
      "current_value": "Initial Agent 5 implementation package needs stronger validation.",
      "requested_value": "Regenerate the latest canonical Agent 5 package with stronger tests, edge cases, and deployment hardening.",
      "comment": "Manual E2E Agent 5 implementation rework test."
    }
  ]
}
```

Expected:

```text
decision = REWORK
target_agent = agent_5
next_node = agent_5
resume_required = true
```

Resume:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume
```

Expected after Agent 5 rework:

```text
status = PENDING_REVIEW
gate_id = macro_review_gateway
review_phase = IMPLEMENTATION
final_artifacts_ref = workspace/COBOL-repo-005-agent1-agent5-manual/output/manifest/agent5_manifest.json
errors = []
```

Re-check canonical latest outputs:

```text
workspace/COBOL-repo-005-agent1-agent5-manual/output/dags/
workspace/COBOL-repo-005-agent1-agent5-manual/output/pyspark/
workspace/COBOL-repo-005-agent1-agent5-manual/output/terraform/
workspace/COBOL-repo-005-agent1-agent5-manual/output/tests/
workspace/COBOL-repo-005-agent1-agent5-manual/output/context/agent5_context/
workspace/COBOL-repo-005-agent1-agent5-manual/output/manifest/agent5_manifest.json
```

Approve final implementation:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/hitl/macro_review_gateway/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "feedback_impact": "IMPLEMENTATION",
  "notes": "Agent 5 regenerated implementation package is approved for final delivery.",
  "open_question_answers": []
}
```

Expected:

```text
decision = APPROVE
next_node = completed
resume_required = true
```

Resume:

```text
POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume
```

Expected final status:

```text
status = COMPLETED
errors = []
final_artifacts_ref = workspace/COBOL-repo-005-agent1-agent5-manual/output/manifest/agent5_manifest.json
```

Important: the manual test is not complete if the final state is still `PENDING_REVIEW`. After the final Agent 5 `APPROVE` decision, you must call `/resume`, and the run must end as `COMPLETED`.

## 9. Final Verification

Endpoint:

```text
GET /pipeline/COBOL-repo-005-agent1-agent5-manual/status
```

Check:

```text
status = COMPLETED
errors = []
state.gates.human_gateway.status = PASSED
state.gates.agent_4_review.status = PASSED
state.gates.macro_review_gateway.status = PASSED
artifact_refs.analysis_report_ref populated
artifact_refs.technical_spec_ref populated
artifact_refs.functional_spec_ref populated
artifact_refs.future_state_brief_ref populated
artifact_refs.build_spec_ref populated
artifact_refs.migration_plan_ref populated
artifact_refs.final_artifacts_ref = workspace/COBOL-repo-005-agent1-agent5-manual/output/manifest/agent5_manifest.json
```

Workspace checks:

```text
workspace/COBOL-repo-005-agent1-agent5-manual/state.json
workspace/COBOL-repo-005-agent1-agent5-manual/hitl_log.jsonl
workspace/COBOL-repo-005-agent1-agent5-manual/output/manifest/agent5_manifest.json
workspace/COBOL-repo-005-agent1-agent5-manual/output/logs/
```

Git safety check:

```powershell
git status --short
```

Expected:

```text
No workspace/ files should be staged or committed.
```

## 10. Troubleshooting Expected Manual Mistakes

If `POST /pipeline/{run_id}/hitl/{gate_id}/decision` returns `404` or a validation error:

```text
Most likely cause: stale or fake question_id in open_question_answers.
Fix: call GET /pipeline/{run_id}/hitl/current again and copy the latest real question_id values.
```

If final approval still shows review pending:

```text
Most likely cause: final APPROVE was accepted but /resume was not called yet.
Fix: call POST /pipeline/COBOL-repo-005-agent1-agent5-manual/resume.
Expected final status: COMPLETED.
```

If Agent 5 reaches max repair attempts:

```text
The orchestrator auto-approves exhausted Agent 5 max-attempt output at the IMPLEMENTATION macro gateway.
Call GET /status and confirm the run reaches COMPLETED after resume.
```

## 11. Optional ETL/Informatica Start Payload

Use this only if you want an Informatica source instead of the COBOL primary run.

```json
{
  "run_id": "etl-repo-005-agent1-agent5-manual",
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

When using this alternate payload, replace every path and endpoint run id in this guide with:

```text
etl-repo-005-agent1-agent5-manual
```
