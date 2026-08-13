# About Agent 3: Business Analysis Agent

## 1. Agent Identity

| Question | Answer |
|---|---|
| Agent number | 3 |
| Agent name | Business Analysis Agent |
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
| `analysis_report_ref` | Required | Legacy analysis facts |
| `technical_spec_ref` | Required | Technical documentation from Agent 2 |
| `functional_spec_ref` | Required | Business/functional documentation from Agent 2 |
| `metadata_sidecar_ref` | Optional / Required? |  |

## 4. Artifact Files Consumed

| Upstream artifact | Expected path or ref | Required or optional? | What fields/content do you use? |
|---|---|---|---|
| Agent 1 legacy analysis report | `state.analysis_report_ref` | Required |  |
| Agent 2 technical spec | `state.technical_spec_ref` | Required |  |
| Agent 2 functional spec | `state.functional_spec_ref` | Required |  |

## 5. Outputs Produced

| Output artifact | Expected path | Format | Consumer |
|---|---|---|---|
| Future-state brief |  | Markdown / JSON | Macro Gate 3, Agent 4 |

## 6. Global State Fields Updated

| State field updated | Value/path written | Required for downstream? |
|---|---|---|
| `future_state_brief_ref` |  | Yes |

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
| Missing Agent 2 specs |  |  |

## 11. Confidence, Review, And HITL Signals

| Question | Answer |
|---|---|
| Does your agent produce confidence scores? |  |
| Where are confidence scores stored? |  |
| What outputs should humans review? | Future-state brief / redesign flags |
| What low-confidence items should downstream agents treat carefully? |  |

## 12. Downstream Contract

| Downstream consumer | File/ref they should use | Notes |
|---|---|---|
| Macro Gate 3 | `future_state_brief_ref` |  |
| Agent 4 | `future_state_brief_ref` |  |

## 13. Responsibilities Boundary

Your agent owns:

- Future-state business/design brief
- Redesign flags
- Business-level migration recommendations

Your agent does not own:

- Legacy parsing
- Final architecture diagrams
- PySpark/DAG/Terraform generation

## 14. Local/Docker Run Instructions

```powershell
# Add exact commands here
```

## 15. Sign-Off Checklist

- [ ] Agent can run successfully with Agent 1 and Agent 2 artifacts.
- [ ] Agent writes outputs under `workspace/{run_id}/output/...`.
- [ ] Agent updates only `future_state_brief_ref`.
- [ ] Agent does not mutate orchestrator-owned state fields.
- [ ] Macro Gate 3 can review the documented future-state output.
