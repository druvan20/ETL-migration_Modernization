# About Agent 4: Architecture Agent

## 1. Agent Identity

| Question | Answer |
|---|---|
| Agent number | 4 |
| Agent name | Architecture Agent |
| Owner/developer |  |
| Current status |  |
| Main responsibility in one sentence |  |

## 2. Orchestrator Entrypoint

```python
def run(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

| Question | Answer |
|---|---|
| Do you already expose `run(state)`? |  |
| If yes, file path and function name |  |
| If no, what is the current callable/API entrypoint? |  |
| Does your agent mutate the passed state or return a copied state? |  |

## 3. Inputs Needed From Global State

| State field read | Required or optional? | Why it is needed |
|---|---|---|
| `analysis_report_ref` | Required? | Legacy facts |
| `technical_spec_ref` | Required? | Technical behavior |
| `functional_spec_ref` | Required? | Functional/business behavior |
| `future_state_brief_ref` | Required | Future-state direction from Agent 3 |
| `target_config` | Optional / Required? | Cloud/platform constraints |

## 4. Artifact Files Consumed

| Upstream artifact | Expected path or ref | Required or optional? | What fields/content do you use? |
|---|---|---|---|
| Agent 3 future-state brief | `state.future_state_brief_ref` | Required |  |

## 5. Outputs Produced

| Output artifact | Expected path | Format | Consumer |
|---|---|---|---|
| Migration plan |  | Markdown / JSON | Macro Gate 4, Agent 5 |
| Architecture diagram |  | Mermaid / PNG / SVG / Other | Macro Gate 4 |
| ADRs |  | Markdown / JSON | Macro Gate 4, Agent 5 |
| Build spec |  | JSON | Agent 5 |

## 6. Global State Fields Updated

| State field updated | Value/path written | Required for downstream? |
|---|---|---|
| `migration_plan_ref` |  | Yes |
| `architecture_diagram_ref` |  | Yes |
| `diagram_ref` | Compatibility/general diagram, if used | No / Compatibility |
| `adrs_ref` |  | Recommended |
| `build_spec_ref` |  | Yes |

## 7. Workspace Requirements

| Question | Answer |
|---|---|
| Which workspace folders must exist before your agent runs? |  |
| Does your agent create any additional folders? |  |
| Does your agent need local temp/cache folders? |  |

## 8. Standalone API, If Any

| Question | Answer |
|---|---|
| Does your agent expose a standalone API endpoint? |  |
| Endpoint path |  |
| Example request payload |  |
| Example successful response |  |

## 9. Success Criteria

- 
- 
- 

## 10. Failure And Blocking Cases

| Case | Expected behavior | Should orchestrator retry? |
|---|---|---|
| Missing `future_state_brief_ref` |  |  |
| Target platform unclear | Fail / Block / Micro-HITL? |  |

## 11. Confidence, Review, And HITL Signals

| Question | Answer |
|---|---|
| Does your agent produce confidence scores? |  |
| Where are confidence scores stored? |  |
| What outputs should humans review? | Architecture, services, migration plan, build spec |
| What low-confidence items should downstream agents treat carefully? |  |

## 12. Downstream Contract

| Downstream consumer | File/ref they should use | Notes |
|---|---|---|
| Macro Gate 4 | `migration_plan_ref`, `architecture_diagram_ref`, `adrs_ref`, `build_spec_ref` |  |
| Agent 5 | `build_spec_ref`, `migration_plan_ref` |  |

## 13. Responsibilities Boundary

Your agent owns:

- Target architecture
- Migration plan
- Architecture diagrams
- ADRs
- Build specification for Agent 5

Your agent does not own:

- Legacy parsing
- Future-state business recommendation ownership
- Final generated code/Terraform/tests

## 14. Local/Docker Run Instructions

```powershell
# Add exact commands here
```

## 15. Sign-Off Checklist

- [ ] Agent can run successfully with Agent 3 future-state output.
- [ ] Agent writes outputs under `workspace/{run_id}/output/...`.
- [ ] Agent updates only its owned architecture artifact refs.
- [ ] Agent does not mutate orchestrator-owned state fields.
- [ ] Agent 5 can consume the documented `build_spec_ref`.
