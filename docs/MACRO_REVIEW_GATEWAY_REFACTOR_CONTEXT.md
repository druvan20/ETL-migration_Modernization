# Macro Review Gateway Refactor Context

## Purpose

This document captures the orchestrator refactor for replacing the separate downstream macro gates with one reusable Macro Review Gateway.

It is intended as context for the next integration phase before Agent 3 work begins.

## Previous Flow

The previous high-level orchestrator graph used one human gateway after Agent 2, then separate macro gates after Agents 3, 4, and 5:

```text
agent_1
  -> agent_2
  -> human_gateway
  -> agent_3
  -> macro_gate_3
  -> agent_4
  -> macro_gate_4
  -> agent_5
  -> macro_gate_5
  -> completed
```

Current meaning:

```text
human_gateway = review Agent 1 + Agent 2 outputs
macro_gate_3 = review Agent 3 future-state/business-analysis output
macro_gate_4 = review Agent 4 architecture output
macro_gate_5 = review Agent 5 implementation output
```

## Active Flow

The active target flow replaces the three separate macro gates with one reusable gateway:

```text
agent_1
  -> agent_2
  -> human_gateway
  -> agent_3
  -> macro_review_gateway
  -> agent_4
  -> macro_review_gateway
  -> agent_5
  -> macro_review_gateway
  -> completed
```

The Macro Review Gateway should inspect the current review context and decide what to do next.

## Why This Is Better

The current `macro_gate_3`, `macro_gate_4`, and `macro_gate_5` nodes duplicate the same review behavior with different downstream routes.

One Macro Review Gateway gives us:

```text
one review node
one API contract
one frontend review screen model
one place for macro HITL rules
one rework-routing implementation
cleaner graph before Agent 3 integration
```

## Node Name

Active name:

```text
macro_review_gateway
```

Avoid using only `macro_agent` unless it will generate content. The planned responsibility is review/routing, so `macro_review_gateway` is clearer.

## Required State Context

The gateway needs enough context to know what phase it is reviewing.

Possible state fields:

```text
last_completed_agent
current_review_phase
macro_review_stage
```

Current approach:

```text
current_review_phase
```

Possible values:

```text
FUTURE_STATE
ARCHITECTURE
IMPLEMENTATION
```

The node can also infer the phase from run history when a completed Agent 3, Agent 4, or Agent 5 event is present.

## Routing Rules

### Happy Path

```text
agent_3 completed -> macro_review_gateway reviews FUTURE_STATE
approve FUTURE_STATE -> agent_4

agent_4 completed -> macro_review_gateway reviews ARCHITECTURE
approve ARCHITECTURE -> agent_5

agent_5 completed -> macro_review_gateway reviews IMPLEMENTATION
approve IMPLEMENTATION -> completed
```

### Rework Routing

The gateway should route to the earliest affected agent:

| Feedback Impact | Route To |
|---|---|
| `SOURCE_ANALYSIS` | `agent_1` |
| `DOCUMENTATION` | `agent_2` |
| `FUTURE_STATE` | `agent_3` |
| `ARCHITECTURE` | `agent_4` |
| `IMPLEMENTATION` | `agent_5` |

### Reject / Escalate

```text
REJECT -> failed
ESCALATE -> blocked/end
```

## HITL API Behavior

The existing HITL endpoints should still work:

```text
GET /pipeline/{run_id}/hitl/current
POST /pipeline/{run_id}/hitl/classify-feedback
POST /pipeline/{run_id}/hitl/{gate_id}/decision
POST /pipeline/{run_id}/resume
```

Gate ids:

Current active:

```text
human_gateway
macro_review_gateway
```

Compatibility:

```text
macro_gate_3
macro_gate_4
macro_gate_5
```

Keep old gate ids as aliases during transition:

```text
macro_gate_3 -> macro_review_gateway with current_review_phase=FUTURE_STATE
macro_gate_4 -> macro_review_gateway with current_review_phase=ARCHITECTURE
macro_gate_5 -> macro_review_gateway with current_review_phase=IMPLEMENTATION
```

## Review Artifacts By Phase

The gateway should expose different artifacts depending on review phase.

### FUTURE_STATE Review

```text
future_state_brief_ref
analysis_report_ref
technical_spec_ref
functional_spec_ref
metadata_sidecar_ref
```

### ARCHITECTURE Review

```text
adrs_ref
architecture_diagram_ref
diagram_ref
migration_plan_ref
build_spec_ref
future_state_brief_ref
```

### IMPLEMENTATION Review

```text
final_artifacts_ref
build_spec_ref
migration_plan_ref
architecture_diagram_ref
```

## Frontend Impact

Frontend should not need three different macro review screens.

The current HITL current endpoint should return:

```json
{
  "pending": true,
  "gate_id": "macro_review_gateway",
  "review_phase": "ARCHITECTURE",
  "review_scope": ["agent_1", "agent_2", "agent_3", "agent_4"],
  "review_artifacts": [],
  "allowed_decisions": ["APPROVE", "REWORK", "REJECT", "ESCALATE"],
  "feedback_impacts": ["SOURCE_ANALYSIS", "DOCUMENTATION", "FUTURE_STATE", "ARCHITECTURE"]
}
```

## Implementation Checklist

1. Done: add `macro_review_gateway` to orchestrator node names.
2. Done: add `current_review_phase` plus derived phase helper.
3. Done: replace graph edges:

```text
agent_3 -> macro_review_gateway
agent_4 -> macro_review_gateway
agent_5 -> macro_review_gateway
```

4. Done: add routing logic:

```text
approve FUTURE_STATE -> agent_4
approve ARCHITECTURE -> agent_5
approve IMPLEMENTATION -> completed
```

5. Done: keep old macro gate ids as compatibility aliases.
6. Done: update `GET /pipeline/{run_id}/hitl/current`.
7. Done: update feedback classification allowed impacts by phase.
8. Done: update artifact review metadata by phase.
9. Done: update `scripts/check_orchestrator_layer.py`.
10. Done: update tests:

```text
macro review approval routes
macro review rework routes
macro review current endpoint metadata
legacy macro gate alias compatibility
```

11. Done: update docs:

```text
GLOBAL_ORCHESTRATOR_CONTEXT.md
ORCHESTRATOR_IMPLEMENTATION_STATUS.md
architecture Mermaid
```

12. Pending when Docker is available: run Docker validation:

```powershell
docker compose run --rm mmis-api python scripts/check_orchestrator_layer.py
docker compose run --rm mmis-api python -m pytest tests -q
```

## Recommended Timing

Do this before Agent 3 integration if possible.

Reason:

```text
Agent 3 will be the first downstream agent that needs macro review.
Cleaning the macro review design before wiring Agent 3 avoids reworking Agent 3 integration later.
```

## Current Integration Status Before This Refactor

```text
Agent 1 integrated
Agent 2 integrated
Human Gateway refined
HITL rework flow working
Manual ETL repo 005 verification flow documented
Agent 3 pending
Agent 4 pending
Agent 5 pending
```

## Expected End State

```text
High-level orchestrator has one Human Gateway after Agent 2.
High-level orchestrator has one Macro Review Gateway for Agents 3-5.
Frontend has one consistent HITL review contract.
Rework can still route back to any earlier affected agent.
Agent 3 integration can proceed against the cleaner macro review design.
```
