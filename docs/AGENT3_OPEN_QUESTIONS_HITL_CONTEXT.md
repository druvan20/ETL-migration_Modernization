# Agent 3 Open Questions and HITL Context

## Current Flow

The active integration branch is `integration/agent3-orchestrator`.

The high-level orchestrator flow is:

```text
agent_1 -> agent_2 -> human_gateway -> agent_3 -> macro_review_gateway
```

After Agent 3 completes, the orchestrator opens `macro_review_gateway` with:

```text
review_phase = FUTURE_STATE
```

This lets the frontend treat the macro review gateway as one reusable endpoint while using `review_phase` to show the correct review screen.

## Agent 3 Contract

Agent 3 is integrated through:

```text
app/Agents/business_analysis_agent/agent.py
```

The adapter reads:

```text
state.analysis_report_ref
state.technical_spec_ref
state.functional_spec_ref
state.workspace_path
state.target_config
state.rework_instruction optional
```

The adapter writes Agent 3 artifacts under:

```text
workspace/{run_id}/output/docs/business_analysis_agent/artifacts/{run_id}/v{n}/
```

The adapter updates only:

```text
state.future_state_brief_ref
```

The orchestrator node wrapper owns status, history, errors, gates, and open-question extraction.

## Open Questions

Open questions are now first-class orchestrator state, not only markdown text inside Agent 3 artifacts.

The global state contains:

```text
state.open_questions
```

Each question includes:

```text
question_id
question
source_agent
status
artifact_ref
section
review_phase
reviewer_roles
evidence_refs
blocking
answer
answered_by
answered_at
notes
created_at
updated_at
```

For Agent 3, the orchestrator extracts questions from explicit question fields and structured ambiguity/blocker signals in the future-state brief JSON:

```text
open_questions_for_sme
business_rules.rules[*].open_questions
workload_profile.scalability_constraints[*] where blocking_decision_required = true
sizing_cost_assumptions.assumptions[*] where blocking_decision_required = true
governance_review.findings[*] where blocking_decision_required = true
risk_redesign_register.risks[*] where blocking_decision_required = true
input_contract.issues[*] where blocking = true
```

So even if Agent 3 leaves `open_questions_for_sme` empty, the orchestrator still creates reviewer questions when the artifact contains unresolved blockers such as unknown peak volume, unknown SLA throughput, or unknown backfill horizon.

Extracted Agent 3 questions are tagged with:

```text
source_agent = agent_3
review_phase = FUTURE_STATE
artifact_ref = state.future_state_brief_ref
```

Question ids are stable, so if Agent 3 is refreshed and emits the same question again, an existing human answer is preserved.

The orchestrator keeps the reviewer-facing question set intentionally small without using a fixed hard cap. Agent 3 may emit many raw uncertainties in its artifact, but the orchestrator consolidates repeated or similar raw questions into the minimum set that still covers every distinct ambiguity topic.

```text
selection = one question per distinct ambiguity topic
priority  = blocking questions, top-level SME questions, then evidence-backed rule questions
merge     = similar questions keep combined evidence_refs and reviewer_roles
```

This keeps HITL usable for reviewers while still preserving coverage. If there are only two real ambiguities, the reviewer sees two questions. If there are seven genuinely different ambiguities, the reviewer sees seven.

## Frontend-Facing Endpoints

## Simple User Flow

1. Start or resume the pipeline until it pauses at a HITL gate.
2. Frontend calls:

```text
GET /pipeline/{run_id}/hitl/current
```

3. If `pending = true`, frontend renders:

```text
gate_id
review_phase
review_artifacts
open_questions
allowed_decisions
feedback_impacts
```

4. Reviewer reads artifacts and answers only the displayed open questions.
5. If the reviewer enters free-text feedback such as "the project analysis is incomplete", frontend may call:

```text
POST /pipeline/{run_id}/hitl/classify-feedback
```

6. Frontend uses the classifier suggestion to pre-fill `decision_type`, `feedback_impact`, and `target_agent`.
7. Frontend submits the final decision and open-question answers together:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

8. If the response says `next_action = call_resume`, frontend calls:

```text
POST /pipeline/{run_id}/resume
```

9. The orchestrator routes to the preferred agent based on the problem category.

## Endpoint Details

Use this endpoint to get the current pending gate and review metadata:

```text
GET /pipeline/{run_id}/hitl/current
```

When the current gate is `macro_review_gateway` and `review_phase` is `FUTURE_STATE`, the response includes the open Agent 3 questions that are relevant to that review phase.

There are no separate open-question endpoints. Open questions are displayed through `hitl/current` and answered through the normal HITL decision endpoint.

Valid statuses are:

```text
OPEN
ANSWERED
DISMISSED
```

## HITL Review Decision

The frontend can optionally classify the reviewer feedback before submitting the decision:

```text
POST /pipeline/{run_id}/hitl/classify-feedback
```

This endpoint is suggestion-only. It does not save answers and does not mutate state. It helps the UI pre-fill:

```text
decision_type
feedback_impact
target_agent
```

The reviewer submits open-question answers and the gateway decision together:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

Example Agent 3 approval with question answers:

```json
{
  "decision_type": "APPROVE",
  "reviewer": "drgn",
  "notes": "Future-state brief accepted with SME clarifications.",
  "open_question_answers": [
    {
      "question_id": "agent_3_abc123example",
      "answer": "Use the GCP option and keep two years of backfill history.",
      "status": "ANSWERED",
      "notes": "Confirmed with business SME."
    }
  ]
}
```

For Agent 3 future-state review:

```text
gate_id = macro_review_gateway
decision_type = APPROVE or REWORK or REJECT or ESCALATE
feedback_impact = FUTURE_STATE or SOURCE_ANALYSIS or DOCUMENTATION
```

If approved, routing continues to Agent 4 when Agent 4 is integrated:

```text
macro_review_gateway FUTURE_STATE APPROVE -> agent_4
```

If rework is requested, routing goes back to the earliest affected agent based on the feedback impact.

Example rework routing:

```text
SOURCE_ANALYSIS -> agent_1
DOCUMENTATION   -> agent_2
FUTURE_STATE    -> agent_3
ARCHITECTURE    -> agent_4
IMPLEMENTATION  -> agent_5
```

The selected feedback impact becomes the `rework_instruction`, so the preferred agent receives the reviewer problem context on resume.

## Current Validation Notes

Code-level validation completed:

```text
git diff --check
syntax parse for changed Python files
local open-question lifecycle smoke test
Docker focused suite: 31 passed
```

Current Docker validation command:

```powershell
docker compose up -d --build
docker compose run --rm mmis-api python scripts/check_orchestrator_layer.py
docker compose run --rm mmis-api python -m pytest tests/test_business_analysis_agent.py tests/test_gate_routing_and_persistence.py tests/test_orchestrator_smoke.py -q
```

