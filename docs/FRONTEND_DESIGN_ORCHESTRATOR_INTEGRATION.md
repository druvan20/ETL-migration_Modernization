# Frontend Design To Orchestrator Integration

## Purpose

This document maps the frontend dashboard design to the current MMIS high-level orchestrator APIs.

The design is compatible with the current backend shape. Most screens can be powered by the existing pipeline endpoints. A few UI features, especially artifact preview/download and richer confidence metrics, need either frontend derivation from existing state or small backend convenience endpoints later.

## Current Backend Scope

Current integrated runtime branch:

```text
integration/agent4-orchestrator
```

Current working flow:

```text
agent_1 -> agent_2 -> human_gateway -> agent_3 -> macro_review_gateway(FUTURE_STATE) -> agent_4 -> agent_4_review -> macro_review_gateway(ARCHITECTURE)
```

Current not-yet-integrated runtime agent:

```text
agent_5 etl_developer_agent
```

The frontend can now show Architecture as a real runtime phase with an internal `agent_4_review` draft gate and a later `macro_review_gateway` architecture approval gate. Generation should remain queued until Agent 5 is integrated.

## Available API Surface

Use these orchestrator endpoints only for the main product flow:

```text
POST /pipeline/start
GET  /pipeline/{run_id}/status
GET  /pipeline/{run_id}/hitl/current
POST /pipeline/{run_id}/hitl/classify-feedback
POST /pipeline/{run_id}/hitl/{gate_id}/decision
POST /pipeline/{run_id}/resume
```

Agent-specific debug endpoints such as `/agents/analyse/run` should not be used by the frontend product flow.

## Screen-Level Integration Fit

| Frontend Area | Integration Difficulty | Backend Source | Notes |
|---|---:|---|---|
| New Run form | Easy | `POST /pipeline/start` | Direct payload mapping from source repo and migration name. |
| Command Center summary | Easy | `GET /status`, `GET /hitl/current` | Derive phase, review count, errors, progress. |
| Agent Progress timeline | Easy | `state.pipeline_run_history`, `artifact_refs`, `gates` | Agent 1-4 are real; Agent 5 should show queued. |
| Phase Gates cards | Easy | `GET /hitl/current`, `GET /status` | Human Gateway and Macro Review Gateway map cleanly. |
| Human Loop review queue | Easy | `GET /hitl/current` | Existing API returns current pending gate, artifacts, decisions, impacts, open questions. |
| Approve / Changes / Block actions | Easy | `POST /hitl/{gate_id}/decision`, then `POST /resume` | Changes maps to `REWORK`; Block maps to `REJECT` or `ESCALATE`. |
| Open Questions | Easy | `GET /hitl/current`, answered through decision API | No separate open-question endpoint is needed. |
| Decision Trail | Medium | `GET /status` | Use `state.hitl_log` and `state.pipeline_run_history`. A compact timeline endpoint can be added later. |
| Exceptions / Errors | Medium | `state.errors`, `open_questions`, `latest_rework_instruction` | UI can derive cards today; richer severity labels can be added later. |
| Generated Artifacts list | Medium | `artifact_refs`, `review_artifacts` | Backend returns refs/paths. Preview/download endpoint is still needed for browser-friendly access. |
| Artifact markdown preview | Needs small backend addition | future artifact content endpoint | Current refs are filesystem paths, not HTTP URLs. |
| Final packages | Later | `final_artifacts_ref` | Depends on Agent 5 integration. |
| SQLite checkpoints | Current for Agent 4 | Agent 4 checkpoint under `workspace/{run_id}/state/...` | Used to resume Agent 4 after `agent_4_review`. |

## New Run Form Mapping

Frontend fields from the design:

```text
Migration name
Legacy source
Source URI
Delivery profile / target platform
Scheduler
Scale validation
```

Map to `POST /pipeline/start` like this:

```json
{
  "run_id": "etl-repo-005-ui-test",
  "target_config": {
    "pipeline_name": "claims-etl-modernization",
    "source_system": "Informatica",
    "target_platform": "GCP",
    "scheduler": "Cloud Composer",
    "scale_validation": "1B rows",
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

Backend behavior:

```text
/pipeline/start runs Agent 1 and Agent 2.
Then it pauses at human_gateway with status PENDING_REVIEW.
```

## Header And Command Center

Use:

```text
GET /pipeline/{run_id}/status
GET /pipeline/{run_id}/hitl/current
```

Suggested frontend derivations:

| UI Field | Source / Derivation |
|---|---|
| Migration title | `state.target_config.pipeline_name` or `run_id` |
| Current phase | latest pending gate or latest completed agent |
| Gate Progress | count passed gates / total planned gates |
| Human Reviews | count pending gate + open questions needing answer |
| Exceptions | `state.errors.length` plus blocking open questions if desired |
| Scale Gate | `state.target_config.scale_validation` if provided |
| Risk Review badge | show when `pending=true` or errors/open questions exist |

Current phase mapping:

```text
agent_1 running/completed      -> Legacy Analysis
agent_2 running/completed      -> Specifications
human_gateway pending          -> Specifications Review
agent_3 running/completed      -> Future State
macro_review_gateway FUTURE_STATE pending -> Future State Review
agent_4 running/completed      -> Architecture
agent_5 queued                 -> Generation
```

## Agent Progress Timeline

Use `GET /pipeline/{run_id}/status`.

Backend fields:

```text
state.pipeline_run_history
state.status
state.gates
artifact_refs
errors
```

Recommended cards:

| UI Phase | Backend Node / Gate | Current Support |
|---|---|---|
| Legacy Analysis | `agent_1` | Real runtime integrated |
| Specifications | `agent_2`, `human_gateway` | Real runtime integrated |
| Future State | `agent_3`, `macro_review_gateway` with `review_phase=FUTURE_STATE` | Real runtime integrated |
| Architecture | `agent_4`, `agent_4_review`, `macro_review_gateway` with `review_phase=ARCHITECTURE` | Real runtime integrated |
| Generation | `agent_5`, `macro_review_gateway` with `review_phase=IMPLEMENTATION` | Planned, show queued |

Suggested status labels:

```text
Completed       -> node has COMPLETED event and required artifact ref exists
Review          -> current HITL gate is pending for that phase
Queued          -> previous phase not approved yet
Failed          -> latest status FAILED or matching error node
Rework          -> latest decision for that phase is REWORK
```

Confidence display:

```text
Current backend does not expose one universal top-level confidence field.
For now, frontend can:
- display confidence only when present in artifact metadata
- otherwise show status/progress without confidence
- later use a backend-normalized `phase_metrics` field if added
```

## Phase Gates And Human Loop

Use:

```text
GET /pipeline/{run_id}/hitl/current
```

Human Gateway response powers the Specifications review card:

```text
gate_id = human_gateway
review_scope = [agent_1, agent_2]
feedback_impacts = [SOURCE_ANALYSIS, DOCUMENTATION]
review_artifacts = Agent 1 and Agent 2 artifacts
```

Macro Review Gateway response powers the Future State review card:

```text
gate_id = macro_review_gateway
review_phase = FUTURE_STATE
review_scope = [agent_1, agent_2, agent_3]
feedback_impacts = [SOURCE_ANALYSIS, DOCUMENTATION, FUTURE_STATE]
open_questions = Agent 3 ambiguity questions
```

The frontend should render only one active current gate from `/hitl/current`. Older decisions can be shown in the Decision Trail from `/status`.

## Review Queue Card Mapping

Design card fields map like this:

| UI Field | Backend Field |
|---|---|
| Title | derive from `gate_id` and `review_phase` |
| Agent name | `review_scope` or artifact owner |
| Critical/Open badges | derive from pending gate, errors, blocking open questions |
| Confidence | artifact metadata if available; otherwise hide or show unknown |
| Bullet summary | `review_artifacts`, `open_questions`, `latest_rework_instruction`, artifact metadata |
| Reviewer dropdown | frontend-owned reviewer identity / team role |
| Decision note | maps to `notes` in decision request |
| Approve button | `decision_type=APPROVE` |
| Changes button | `decision_type=REWORK` |
| Block button | `decision_type=REJECT` or `ESCALATE` |

Suggested gate titles:

```text
human_gateway -> Approve technical and functional specifications
macro_review_gateway + FUTURE_STATE -> Approve future-state business analysis
macro_review_gateway + ARCHITECTURE -> Approve migration architecture
macro_review_gateway + IMPLEMENTATION -> Approve generated implementation package
```

## Open Questions Flow

Open questions come from:

```text
GET /pipeline/{run_id}/hitl/current
```

They are answered through:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

Example approval with answers:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "data_platform_lead",
  "notes": "Future-state review approved after clarifying scale and PII assumptions.",
  "open_question_answers": [
    {
      "question_id": "agent_3_8cb0ab4ab791",
      "answer": "Use 2 million peak rows per day as the initial sizing placeholder.",
      "status": "ANSWERED",
      "notes": "Temporary estimate until production telemetry is available."
    }
  ]
}
```

Important frontend behavior:

```text
Do not hardcode question ids.
Always copy question_id values from /hitl/current.
Render only current open questions.
Submit answers together with the final gate decision.
After decision response says next_action=call_resume, call /resume.
```

## Approve / Changes / Block Actions

### Approve

```json
{
  "decision_type": "APPROVE",
  "reviewer": "data_platform_lead",
  "notes": "Approved for the next phase."
}
```

Then call:

```text
POST /pipeline/{run_id}/resume
```

Current routes:

```text
human_gateway APPROVE -> agent_3
macro_review_gateway FUTURE_STATE APPROVE -> agent_4
agent_4_review APPROVE -> agent_4 resumes from SQLite checkpoint
macro_review_gateway ARCHITECTURE APPROVE -> agent_5 pending until Agent 5 integration
```

### Changes

For source analysis rework:

```json
{
  "decision_type": "REWORK",
  "reviewer": "data_platform_lead",
  "feedback_impact": "SOURCE_ANALYSIS",
  "notes": "Analysis of the project is incomplete. Re-check source discovery and lineage."
}
```

For documentation rework:

```json
{
  "decision_type": "REWORK",
  "reviewer": "data_platform_lead",
  "feedback_impact": "DOCUMENTATION",
  "notes": "Functional specification needs more detail before architecture generation."
}
```

For future-state rework:

```json
{
  "decision_type": "REWORK",
  "reviewer": "cloud_architect",
  "feedback_impact": "FUTURE_STATE",
  "notes": "Sizing assumptions and target platform recommendation need rework."
}
```

Routes:

```text
SOURCE_ANALYSIS -> agent_1 -> agent_2 -> human_gateway
DOCUMENTATION   -> agent_2 -> human_gateway
FUTURE_STATE    -> agent_3 -> macro_review_gateway(FUTURE_STATE)
ARCHITECTURE    -> agent_4
IMPLEMENTATION  -> agent_5
```

### Block

Use `REJECT` when the run should stop:

```json
{
  "decision_type": "REJECT",
  "reviewer": "cloud_architect",
  "notes": "Cannot proceed because required source ownership is not confirmed."
}
```

Use `ESCALATE` when the run needs a higher authority:

```json
{
  "decision_type": "ESCALATE",
  "reviewer": "cloud_architect",
  "notes": "Escalating scale and retention assumptions to migration steering group."
}
```

## Free-Text Feedback Classifier

The frontend can call this before submitting a decision:

```text
POST /pipeline/{run_id}/hitl/classify-feedback
```

Example:

```json
{
  "feedback": "The analysis of the project is not done and lineage is missing."
}
```

Expected suggestion:

```json
{
  "suggested_decision_type": "REWORK",
  "suggested_feedback_impact": "SOURCE_ANALYSIS",
  "suggested_target_agent": "agent_1"
}
```

This endpoint does not save anything. It is useful for pre-filling the Changes form.

## Generated Artifacts Screen

Current backend source:

```text
GET /pipeline/{run_id}/status -> artifact_refs
GET /pipeline/{run_id}/hitl/current -> review_artifacts for current gate
```

Important refs:

```text
analysis_report_ref
manifest_ref
technical_spec_ref
functional_spec_ref
metadata_sidecar_ref
future_state_brief_ref
architecture_diagram_ref later
migration_plan_ref later
build_spec_ref later
final_artifacts_ref later
```

Current limitation:

```text
Artifact refs are workspace paths, not browser-readable URLs.
```

Recommended next backend endpoint for frontend artifact preview/download:

```text
GET /pipeline/{run_id}/artifacts/{artifact_key}
GET /pipeline/{run_id}/artifacts/{artifact_key}/download
```

Possible artifact keys:

```text
analysis_report
technical_spec
functional_spec
metadata_sidecar
future_state_brief
architecture_diagram
migration_plan
build_spec
final_artifacts
```

Until this is added, frontend can list artifact refs but should not assume it can fetch file content directly from the browser.

## Logs And Decision Trail

Use:

```text
GET /pipeline/{run_id}/status
```

Render logs from:

```text
state.pipeline_run_history
state.hitl_log
state.errors
```

Suggested timeline rows:

```text
bootstrap INITIALISED
agent_1 STARTED / COMPLETED
agent_2 STARTED / COMPLETED
human_gateway PENDING_REVIEW / PASSED / REWORK_REQUESTED
agent_3 STARTED / COMPLETED
macro_review_gateway PENDING_REVIEW / PASSED / REWORK_REQUESTED
```

Phoenix remains a developer observability UI:

```text
http://localhost:6006
```

The product frontend should not depend on Phoenix for user-facing logs.

## Exceptions Panel

Use:

```text
state.errors
open_questions where blocking=true
latest_rework_instruction
```

Suggested cards:

| UI Card Type | Backend Source |
|---|---|
| Error | `state.errors[*]` |
| Warning | blocking open question or artifact uncertainty |
| Manual approval required | `pending=true` from `/hitl/current` |
| Rework active | latest decision is `REWORK` |

Current backend errors include:

```text
error_type
message
node_name
recoverable
timestamp
details
```

## Delivery / Final Packages

The design's final package section is correct for the final target state, but it depends on Agent 5.

Current behavior:

```text
Code Bundle, IaC Bundle, Test Bundle should show Pending/Queued.
```

Future source:

```text
final_artifacts_ref from agent_5
```

## Frontend Polling Model

Suggested simple loop:

```text
1. POST /pipeline/start
2. Poll GET /pipeline/{run_id}/status every 3-5 seconds while RUNNING
3. When status=PENDING_REVIEW, call GET /pipeline/{run_id}/hitl/current
4. Render review queue and open questions
5. Submit decision
6. If next_action=call_resume, POST /pipeline/{run_id}/resume
7. Repeat from step 2
```

Avoid aggressive polling while an agent is running; Agent 1 and Agent 2 can take time on real repositories.

## Recommended Frontend Data Model

```ts
type PipelineViewModel = {
  runId: string;
  status: string;
  currentPhase: string;
  phaseCards: PhaseCard[];
  pendingReview?: HitlReview;
  artifactCards: ArtifactCard[];
  errors: PipelineError[];
  decisionTrail: TimelineEvent[];
};
```

Phase cards can be derived frontend-side for now. A future backend summary endpoint could return this directly.

## Small Backend Enhancements To Make Frontend Easier

These are not blockers for initial integration:

```text
1. GET /pipeline/{run_id}/summary
   Return normalized phase cards, counts, current phase, and risk badges.

2. GET /pipeline/{run_id}/artifacts
   Return artifact list with label, owner, type, version, previewable, downloadable.

3. GET /pipeline/{run_id}/artifacts/{artifact_key}
   Return markdown/json text content for preview.

4. GET /pipeline/{run_id}/timeline
   Return compact logs + HITL decisions + errors for the Decision Trail.

5. Add normalized confidence/coverage metrics to state or artifact metadata.
   This would power the exact confidence percentages shown in the design.
```

## Integration Verdict

The frontend design is a good fit for the current orchestrator.

Ready now:

```text
New Run
Progress
Gates
HITL Review Queue
Approve / Changes / Block
Open Questions
Decision Trail from existing state
Exceptions from existing state
Artifact list by refs
```

Needs small backend support later:

```text
Browser artifact preview/download
Normalized confidence metrics
Compact dashboard summary endpoint
Final packages after Agent 5
SQLite checkpoints if the architecture moves away from JSON persistence
```
