# ETL Repo 005 Manual HITL Verification Flow

This document verifies the current high-level orchestrator flow:

```text
Agent 1 -> Agent 2 -> Human Gateway
REWORK -> Agent 1 or Agent 2 -> Human Gateway
APPROVE -> Agent 3
```

Agent 3 is now integrated on `integration/agent3-orchestrator`. Approval followed by resume runs Agent 3 and opens `macro_review_gateway` with `review_phase=FUTURE_STATE`.

## 0. Start Services

Run from the repo root:

```powershell
cd C:\Users\drgn\Product\ETL_Migration_Intelligence_System
docker compose up -d --build
docker compose ps
```

Expected services:

```text
mmis-api       Up   0.0.0.0:8000->8000
mmis-phoenix   Up   0.0.0.0:6006->6006
```

Open:

```text
http://localhost:8000/docs
http://localhost:6006
```

If only code changed and images are already built, this is enough:

```powershell
docker compose restart mmis-api
```

## 1. Start Pipeline

Endpoint:

```text
POST /pipeline/start
```

Use a fresh run id so old artifacts do not confuse the test:

```json
{
  "run_id": "etl-repo-005-hitl-manual-test",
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

Expected response after Agent 1 and Agent 2 complete:

```text
status: PENDING_REVIEW
entry_node: agent_1
workspace_path: workspace/etl-repo-005-hitl-manual-test
errors: []
```

Expected artifact refs:

```text
manifest_ref: workspace/etl-repo-005-hitl-manual-test/output/docs/manifest/manifest.json
analysis_report_ref: workspace/etl-repo-005-hitl-manual-test/output/context/legacy_analysis_report.json
technical_spec_ref: workspace/etl-repo-005-hitl-manual-test/output/docs/document_code_agent/artifacts/etl-repo-005-hitl-manual-test/v1/technical_spec_v1.md
functional_spec_ref: workspace/etl-repo-005-hitl-manual-test/output/docs/document_code_agent/artifacts/etl-repo-005-hitl-manual-test/v1/functional_spec_v1.md
metadata_sidecar_ref: workspace/etl-repo-005-hitl-manual-test/output/docs/document_code_agent/artifacts/etl-repo-005-hitl-manual-test/v1/metadata_sidecar.json
```

## 2. Check Pipeline Status

Endpoint:

```text
GET /pipeline/{run_id}/status
```

Path value:

```text
etl-repo-005-hitl-manual-test
```

Expected:

```text
status: PENDING_REVIEW
gates.human_gateway.status: PENDING
errors: []
```

Also check run history contains:

```text
bootstrap
agent_1 STARTED
agent_1 COMPLETED
agent_2 STARTED
agent_2 COMPLETED
human_gateway PENDING_REVIEW
```

## 3. Get Current HITL Gate

Endpoint:

```text
GET /pipeline/{run_id}/hitl/current
```

Expected:

```text
pending: true
gate_id: human_gateway
gate_status: PENDING
review_scope: ["agent_1", "agent_2"]
feedback_impacts: ["SOURCE_ANALYSIS", "DOCUMENTATION"]
allowed_decisions: ["APPROVE", "REWORK", "REJECT", "ESCALATE"]
```

Expected review artifacts include:

```text
Legacy Analysis Report
Ingestion Manifest
Technical Specification
Functional Specification
Metadata Sidecar
```

## 4. Classify Free-Text Feedback

Endpoint:

```text
POST /pipeline/{run_id}/hitl/classify-feedback
```

Payload:

```json
{
  "feedback": "analysis of the project is not done"
}
```

Expected:

```text
suggested_decision_type: REWORK
suggested_feedback_impact: SOURCE_ANALYSIS
suggested_target_agent: agent_1
```

This confirms frontend free text can be mapped to the correct rework target.

## 5. Submit HITL Rework To Agent 1

Endpoint:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

Path values:

```text
run_id: etl-repo-005-hitl-manual-test
gate_id: human_gateway
```

Payload:

```json
{
  "decision_type": "REWORK",
  "reviewer": "drgn",
  "feedback_impact": "SOURCE_ANALYSIS",
  "notes": "Analysis of the project is not done. Please re-check source discovery, lineage, and business rule extraction.",
  "amendments": [
    {
      "artifact_ref": "workspace/etl-repo-005-hitl-manual-test/output/context/legacy_analysis_report.json",
      "section": "Project analysis",
      "field_path": null,
      "current_value": "Current project analysis is incomplete.",
      "requested_value": "Re-analyze the full project and include missing assets, lineage, business rules, and open questions.",
      "comment": "Reviewer says the project analysis is not complete."
    }
  ]
}
```

Expected:

```text
status: REWORK_REQUESTED
gate_status: REWORK_REQUESTED
pipeline_status: PENDING_REVIEW
decision: REWORK
target_agent: agent_1
next_node: agent_1
resume_required: true
next_action: call_resume
```

## 6. Resume After Agent 1 Rework

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Path value:

```text
etl-repo-005-hitl-manual-test
```

Expected route:

```text
agent_1 -> agent_2 -> human_gateway
```

Expected response:

```text
next_node: agent_1
status: PENDING_REVIEW
errors: []
```

Expected new Agent 2 refs should point to `v2` under the run workspace:

```text
technical_spec_ref: workspace/etl-repo-005-hitl-manual-test/output/docs/document_code_agent/artifacts/etl-repo-005-hitl-manual-test/v2/technical_spec_v2.md
functional_spec_ref: workspace/etl-repo-005-hitl-manual-test/output/docs/document_code_agent/artifacts/etl-repo-005-hitl-manual-test/v2/functional_spec_v2.md
metadata_sidecar_ref: workspace/etl-repo-005-hitl-manual-test/output/docs/document_code_agent/artifacts/etl-repo-005-hitl-manual-test/v2/metadata_sidecar.json
```

If Swagger shows `Failed to fetch`, the request may still be running. Use PowerShell:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/pipeline/etl-repo-005-hitl-manual-test/resume" `
  -TimeoutSec 900
```

## 7. Check HITL Current Again

Endpoint:

```text
GET /pipeline/{run_id}/hitl/current
```

Expected:

```text
pending: true
gate_id: human_gateway
gate_status: PENDING
latest_rework_instruction: present
```

The `latest_rework_instruction` should include:

```text
decision: REWORK
feedback_impact: SOURCE_ANALYSIS
target_agent: agent_1
notes: Analysis of the project is not done...
```

## 8. Approve Human Gateway

Endpoint:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

Path values:

```text
run_id: etl-repo-005-hitl-manual-test
gate_id: human_gateway
```

Payload:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Agent 1 analysis and Agent 2 documentation are approved."
}
```

Expected:

```text
status: PASSED
gate_status: PASSED
decision: APPROVE
target_agent: null
next_node: agent_3
resume_required: true
next_action: call_resume
```

## 9. Resume After Approval

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Expected current integration behavior:

```text
next_node: agent_3
status: PENDING_REVIEW
future_state_brief_ref: populated
gate_id: macro_review_gateway
review_phase: FUTURE_STATE
```

## 10. Optional Documentation Rework To Agent 2

To test Agent 2-only rework, restart with another fresh run id and repeat until the Human Gateway is pending. Then submit:

```json
{
  "decision_type": "REWORK",
  "reviewer": "drgn",
  "feedback_impact": "DOCUMENTATION",
  "notes": "Functional spec needs more detail.",
  "amendments": [
    {
      "artifact_ref": "workspace/etl-repo-005-hitl-manual-test/output/docs/document_code_agent/artifacts/etl-repo-005-hitl-manual-test/v1/functional_spec_v1.md",
      "section": "Data Flow Narrative",
      "field_path": null,
      "current_value": "Current narrative is incomplete.",
      "requested_value": "Add more detailed functional explanation of the Informatica mapping and transformations.",
      "comment": "Reviewer requested clearer functional documentation."
    }
  ]
}
```

Expected:

```text
target_agent: agent_2
next_node: agent_2
resume_required: true
```

After resume:

```text
agent_2 -> human_gateway
status: PENDING_REVIEW
v2 docs produced under workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v2
```

## 11. Phoenix Trace Check

Open:

```text
http://localhost:6006
```

Expected traces/spans should show activity for:

```text
agent_1
agent_2
human_gateway
```

## 12. Success Criteria

Manual test is successful when:

```text
POST /pipeline/start reaches PENDING_REVIEW
GET /hitl/current returns review metadata
POST /hitl/classify-feedback maps analysis complaint to SOURCE_ANALYSIS / agent_1
POST /hitl/human_gateway/decision accepts REWORK
POST /resume reruns Agent 1 and Agent 2
Human Gateway opens again
Agent 2 refs point to workspace/.../v2 after rework
APPROVE routes to agent_3
Resume after approval runs Agent 3 and opens Macro Review Gateway
```

No runtime folders should be committed:

```text
workspace/
outputs/
.env
```
