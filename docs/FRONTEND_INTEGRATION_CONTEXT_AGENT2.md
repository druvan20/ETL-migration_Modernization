# Frontend Integration Context: Agent 1 + Agent 2 + Agent 3 + HITL

## Purpose

This document is for frontend engineers building against the current MMIS high-level orchestrator integration branch.

It covers the runnable flow through Agent 1, Agent 2, Human Gateway, Agent 3, Macro Review Gateway, and Agent 3 open questions.

## Branch

Use:

```text
integration/agent3-orchestrator
```

```powershell
git fetch origin
git checkout integration/agent3-orchestrator
git pull origin integration/agent3-orchestrator
```

## Current Backend Status

Implemented and working:

```text
High-level orchestrator
Agent 1 Analyse Code integration
Agent 2 Document Code integration
Agent 3 Business Analysis integration
Human Gateway after Agent 2
Macro Review Gateway after Agent 3
HITL current-review metadata API
HITL free-text feedback classifier API
HITL decision API with open_question_answers
Phoenix tracing
Workspace-based artifact output
```

Not integrated yet:

```text
Agent 4 real entrypoint
Agent 5 real entrypoint
Frontend UI
Artifact download/view endpoint
```

Current runnable path:

```text
agent_1 -> agent_2 -> human_gateway -> agent_3 -> macro_review_gateway(FUTURE_STATE)
```

After `macro_review_gateway` approval, routing moves to `agent_4`, but Agent 4 is not integrated yet.

## Local Services

```powershell
cd C:\Users\drgn\Product\ETL_Migration_Intelligence_System
docker compose up -d --build
docker compose ps
```

```text
Swagger: http://localhost:8000/docs
Phoenix: http://localhost:6006
```

## Pipeline API Surface

```text
POST /pipeline/start
GET  /pipeline/{run_id}/status
GET  /pipeline/{run_id}/hitl/current
POST /pipeline/{run_id}/hitl/classify-feedback
POST /pipeline/{run_id}/hitl/{gate_id}/decision
POST /pipeline/{run_id}/resume
```

## Frontend State Machine

Suggested UI states:

```text
IDLE
STARTING
RUNNING
PENDING_HITL
SUBMITTING_HITL_DECISION
RESUMING
FAILED
BLOCKED
COMPLETED
```

Derive the current screen from:

```text
status
gates
artifact_refs
state.pipeline_run_history
errors
```

## Start Pipeline

Endpoint:

```text
POST /pipeline/start
```

Example ETL Repo 005 payload:

```json
{
  "run_id": "etl-repo-005-frontend-test",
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

Expected after Agent 1 and Agent 2:

```text
status = PENDING_REVIEW
gate = human_gateway
artifact_refs.analysis_report_ref != null
artifact_refs.technical_spec_ref != null
artifact_refs.functional_spec_ref != null
artifact_refs.metadata_sidecar_ref != null
```

## Get Current HITL Review

Endpoint:

```text
GET /pipeline/{run_id}/hitl/current
```

Human Gateway example:

```json
{
  "pending": true,
  "gate_id": "human_gateway",
  "review_phase": null,
  "review_scope": ["agent_1", "agent_2"],
  "feedback_impacts": ["SOURCE_ANALYSIS", "DOCUMENTATION"],
  "open_questions": []
}
```

Agent 3 Macro Review example:

```json
{
  "pending": true,
  "gate_id": "macro_review_gateway",
  "review_phase": "FUTURE_STATE",
  "review_scope": ["agent_1", "agent_2", "agent_3"],
  "feedback_impacts": ["SOURCE_ANALYSIS", "DOCUMENTATION", "FUTURE_STATE"],
  "open_questions": [
    {
      "question_id": "agent_3_...",
      "question": "What value should Architecture use for Peak-day sizing basis?...",
      "source_agent": "agent_3",
      "status": "OPEN",
      "review_phase": "FUTURE_STATE",
      "blocking": true
    }
  ]
}
```

Frontend should render:

```text
review_artifacts
allowed_decisions
feedback_impacts
open_questions
latest_rework_instruction
```

## Open Questions

Open questions are not a separate endpoint.

Frontend gets them from:

```text
GET /pipeline/{run_id}/hitl/current
```

Frontend answers them through:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

Open questions are generated from Agent 3 explicit questions and structured blockers:

```text
open_questions_for_sme
business_rules.rules[*].open_questions
workload_profile.scalability_constraints[*].blocking_decision_required
sizing_cost_assumptions.assumptions[*].blocking_decision_required
governance_review.findings[*].blocking_decision_required
risk_redesign_register.risks[*].blocking_decision_required
input_contract.issues[*].blocking
```

There is no hardcoded question count. The backend consolidates repeated/similar questions into the minimum set that still covers distinct ambiguity topics.

## Classify Free-Text Feedback

Endpoint:

```text
POST /pipeline/{run_id}/hitl/classify-feedback
```

Example:

```json
{
  "feedback": "Sizing assumptions and future-state recommendation need clarification before approval."
}
```

Expected suggestion at Macro Review:

```json
{
  "suggested_decision_type": "REWORK",
  "suggested_feedback_impact": "FUTURE_STATE",
  "suggested_target_agent": "agent_3"
}
```

This endpoint is suggestion-only and does not mutate state.

## Submit HITL Decision

Endpoint:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

Human Gateway approve:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "frontend_user",
  "notes": "Agent 1 analysis and Agent 2 documentation are approved."
}
```

Expected:

```text
next_node = agent_3
next_action = call_resume
```

Source analysis rework:

```json
{
  "decision_type": "REWORK",
  "reviewer": "frontend_user",
  "feedback_impact": "SOURCE_ANALYSIS",
  "notes": "Analysis of the project is not complete. Re-check source discovery and lineage."
}
```

Expected route:

```text
agent_1
```

Documentation rework:

```json
{
  "decision_type": "REWORK",
  "reviewer": "frontend_user",
  "feedback_impact": "DOCUMENTATION",
  "notes": "Functional spec needs more detail."
}
```

Expected route:

```text
agent_2
```

Macro Review approve with open question answers:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "frontend_user",
  "notes": "Future-state review approved after clarifying open questions.",
  "open_question_answers": [
    {
      "question_id": "agent_3_8cb0ab4ab791",
      "answer": "Use 2 million peak rows per day as initial sizing placeholder.",
      "status": "ANSWERED",
      "notes": "Temporary baseline until production telemetry is available."
    }
  ]
}
```

Expected route:

```text
agent_4
```

Agent 4 is not integrated yet.

Macro Review rework to Agent 3:

```json
{
  "decision_type": "REWORK",
  "reviewer": "frontend_user",
  "feedback_impact": "FUTURE_STATE",
  "notes": "Open question answers materially change the future-state recommendation. Agent 3 must regenerate.",
  "open_question_answers": [
    {
      "question_id": "agent_3_8cb0ab4ab791",
      "answer": "Use 10 million peak rows per day.",
      "status": "ANSWERED",
      "notes": "FinOps supplied updated estimate."
    }
  ]
}
```

Expected route:

```text
agent_3
```

## Resume Pipeline

Endpoint:

```text
POST /pipeline/{run_id}/resume
```

Call this when:

```text
resume_required = true
next_action = call_resume
```

Expected routes:

```text
SOURCE_ANALYSIS rework -> agent_1 -> agent_2 -> human_gateway
DOCUMENTATION rework   -> agent_2 -> human_gateway
Human approve          -> agent_3 -> macro_review_gateway(FUTURE_STATE)
FUTURE_STATE rework    -> agent_3 -> macro_review_gateway(FUTURE_STATE)
FUTURE_STATE approve   -> agent_4 placeholder/not integrated yet
```

## Artifact Refs

Current artifact refs are filesystem paths, not browser download URLs.

Important refs:

```text
analysis_report_ref
technical_spec_ref
functional_spec_ref
metadata_sidecar_ref
future_state_brief_ref
```

A future frontend-friendly artifact endpoint may be added later:

```text
GET /pipeline/{run_id}/artifacts?artifact_ref=...
```

## Error Handling

If a response contains errors, show:

```text
error_type
message
node_name
recoverable
details
```

If approval from Agent 3 macro review routes to Agent 4 and then fails, Agent 4 is not integrated yet. It does not mean Agent 1/2/3 failed.

## Phoenix

```text
http://localhost:6006
```

Expected spans now include:

```text
agent_1
agent_2
human_gateway
agent_3
macro_review_gateway
```

## Full Manual Runbook

```text
docs/create run.md
```

## Backend Contact Points

```text
app/routers/pipeline.py
app/Agents/orchestrator/hitl.py
app/Agents/orchestrator/open_questions.py
app/mmis_global_state.py
docs/create run.md
```
