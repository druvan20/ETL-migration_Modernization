# Manual E2E Test: Agent 1 To Agent 4

## Goal

Use Docker and the orchestrator API to manually verify:

```text
Agent 1 -> Agent 2 -> human_gateway -> Agent 3 -> macro_review_gateway(FUTURE_STATE) -> Agent 4 -> agent_4_review -> macro_review_gateway(ARCHITECTURE)
```

This guide stops before Agent 5 because Agent 5 is not integrated yet.

## 1. Start The Stack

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

Check container memory when needed:

```powershell
docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.CPUPerc}}"
```

## 2. Start A Pipeline

Endpoint:

```text
POST /pipeline/start
```

Body:

```json
{
  "run_id": "etl-repo-005-agent4-e2e",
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

Expected:

```text
status = PENDING_REVIEW
current gate = human_gateway
analysis_report_ref populated
technical_spec_ref populated
functional_spec_ref populated
metadata_sidecar_ref populated
```

## 3. Check Status

Endpoint:

```text
GET /pipeline/etl-repo-005-agent4-e2e/status
```

Check:

```text
state.status = PENDING_REVIEW
state.gates.human_gateway.status = PENDING
errors = []
```

## 4. Get Current HITL Review

Endpoint:

```text
GET /pipeline/etl-repo-005-agent4-e2e/hitl/current
```

Expected:

```text
pending = true
gate_id = human_gateway
review_scope includes agent_1 and agent_2
review_artifacts includes analysis report, manifest, technical spec, functional spec, metadata sidecar
```

## 5. Approve Human Gateway

Endpoint:

```text
POST /pipeline/etl-repo-005-agent4-e2e/hitl/human_gateway/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Agent 1 analysis and Agent 2 documentation are approved for future-state analysis."
}
```

Expected:

```text
gate_status = PASSED
next_node = agent_3
next_action = call_resume
```

## 6. Resume To Agent 3

Endpoint:

```text
POST /pipeline/etl-repo-005-agent4-e2e/resume
```

Expected:

```text
Agent 3 runs.
future_state_brief_ref is populated.
status = PENDING_REVIEW
current gate = macro_review_gateway
review_phase = FUTURE_STATE
```

## 7. Review Future State And Open Questions

Endpoint:

```text
GET /pipeline/etl-repo-005-agent4-e2e/hitl/current
```

Expected:

```text
gate_id = macro_review_gateway
review_phase = FUTURE_STATE
open_questions may contain compact ambiguity questions
```

Open questions are generated from artifact ambiguity signals. They are not hardcoded. The exact question ids can change from run to run.

## 8. Approve Future State

Use the real `question_id` values returned from step 7 if open questions exist.

Endpoint:

```text
POST /pipeline/etl-repo-005-agent4-e2e/hitl/macro_review_gateway/decision
```

Example without open questions:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Future-state brief is approved for architecture generation."
}
```

Example with open-question answers:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Future-state brief is approved after clarifying sizing and governance assumptions.",
  "open_question_answers": [
    {
      "question_id": "copy-real-question-id-from-hitl-current",
      "answer": "Use 24 months of backfill and validate peak throughput against scheduler history before final cutover.",
      "status": "ANSWERED",
      "notes": "Confirmed by migration owner."
    }
  ]
}
```

Expected:

```text
gate_status = PASSED
next_node = agent_4
next_action = call_resume
```

## 9. Resume To Agent 4

Endpoint:

```text
POST /pipeline/etl-repo-005-agent4-e2e/resume
```

Expected:

```text
Agent 4 creates draft architecture artifacts.
Agent 4 pauses at agent_4_review.
status = PENDING_REVIEW
```

## 10. Review Agent 4 Draft

Endpoint:

```text
GET /pipeline/etl-repo-005-agent4-e2e/hitl/current
```

Expected:

```text
gate_id = agent_4_review
review_scope includes agent_4
review_artifacts includes migration_plan_draft.md and review_manifest.json
```

## 11A. Approve Agent 4 Draft

Endpoint:

```text
POST /pipeline/etl-repo-005-agent4-e2e/hitl/agent_4_review/decision
```

Body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Agent 4 draft architecture is approved for final artifact generation."
}
```

Expected:

```text
gate_status = PASSED
next_node = agent_4
next_action = call_resume
```

Then resume:

```text
POST /pipeline/etl-repo-005-agent4-e2e/resume
```

Expected:

```text
Agent 4 resumes from SQLite checkpoint.
adrs_ref populated
architecture_diagram_ref populated
diagram_ref populated
migration_plan_ref populated
build_spec_ref populated
current gate = macro_review_gateway
review_phase = ARCHITECTURE
```

## 11B. Rework Agent 4 Draft

Use this instead of 11A when the draft needs changes before finalization.

Endpoint:

```text
POST /pipeline/etl-repo-005-agent4-e2e/hitl/agent_4_review/decision
```

Body:

```json
{
  "decision_type": "REWORK",
  "reviewer": "drgn",
  "feedback_impact": "ARCHITECTURE",
  "notes": "Revise the architecture draft before final artifact generation.",
  "amendments": [
    {
      "artifact_ref": "workspace/etl-repo-005-agent4-e2e/output/docs/architecture_agent/artifacts/etl-repo-005-agent4-e2e/v1/migration_plan_draft.md",
      "section": "Data platform topology",
      "field_path": null,
      "current_value": "Topology needs clarification.",
      "requested_value": "Clarify Dataproc, BigQuery, Cloud Composer, checkpointing, and rollback boundaries.",
      "comment": "Reviewer requested clearer architecture boundaries."
    }
  ]
}
```

Then call:

```text
POST /pipeline/etl-repo-005-agent4-e2e/resume
```

Expected:

```text
Agent 4 regenerates the affected draft sections.
agent_4_review opens again.
```

## 12. Review Architecture Macro Gate

Endpoint:

```text
GET /pipeline/etl-repo-005-agent4-e2e/hitl/current
```

Expected:

```text
gate_id = macro_review_gateway
review_phase = ARCHITECTURE
review_artifacts includes Agent 4 final architecture refs
```

You can approve this gate, but do not resume into Agent 5 unless intentionally testing the pending Agent 5 placeholder.

Approval body:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Architecture package is approved. Stop here until Agent 5 is integrated."
}
```

## 13. Logs And Artifacts

Runtime files:

```text
workspace/{run_id}/state.json
workspace/{run_id}/hitl_log.jsonl
workspace/{run_id}/output/...
```

Container logs:

```powershell
docker compose logs --tail 200 mmis-api
docker compose logs -f mmis-api
```

Phoenix:

```text
http://localhost:6006
```

## 14. Success Criteria

```text
Agent 1 refs are populated.
Agent 2 refs are populated.
human_gateway approval routes to Agent 3.
Agent 3 future_state_brief_ref is populated.
macro_review_gateway FUTURE_STATE approval routes to Agent 4.
Agent 4 pauses at agent_4_review.
Agent 4 approval resumes from SQLite checkpoint.
Agent 4 final refs are populated.
macro_review_gateway ARCHITECTURE opens.
No runtime workspace files are committed to git.
```
