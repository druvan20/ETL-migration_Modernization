# About Agent 2: Document Code Agent

## 1. Agent Identity

| Question | Answer |
|---|---|
| Agent number | 2 |
| Agent name | Document Code Agent |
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
| `analysis_report_ref` | Required | Agent 1 legacy analysis handoff package |

## 4. Artifact Files Consumed

| Upstream artifact | Expected path or ref | Required or optional? | What fields/content do you use? |
|---|---|---|---|
| Agent 1 legacy analysis report | `state.analysis_report_ref` | Required |  |

## 5. Outputs Produced

| Output artifact | Expected path | Format | Consumer |
|---|---|---|---|
| Technical specification |  | Markdown / JSON | Human Gateway, Agent 3 |
| Functional specification |  | Markdown / JSON | Human Gateway, Agent 3 |
| Metadata sidecar |  | JSON | Human Gateway, downstream agents |

## 6. Global State Fields Updated

| State field updated | Value/path written | Required for downstream? |
|---|---|---|
| `technical_spec_ref` |  | Yes |
| `functional_spec_ref` |  | Yes |
| `metadata_sidecar_ref` |  | Recommended |
| `tech_function_spec_ref` | Compatibility only, if still used | No / Compatibility |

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
| Missing `analysis_report_ref` |  |  |

## 11. Confidence, Review, And HITL Signals

| Question | Answer |
|---|---|
| Does your agent produce confidence scores? |  |
| Where are confidence scores stored? |  |
| What outputs should humans review? | Technical and functional specs |
| What low-confidence items should downstream agents treat carefully? |  |

## 12. Downstream Contract

| Downstream consumer | File/ref they should use | Notes |
|---|---|---|
| Human Gateway | `technical_spec_ref`, `functional_spec_ref`, `metadata_sidecar_ref` |  |
| Agent 3 |  |  |

## 13. Responsibilities Boundary

Your agent owns:

- Technical documentation generation
- Functional documentation generation
- Documentation metadata sidecar

Your agent does not own:

- Legacy source parsing
- Future-state recommendation
- Architecture generation
- Implementation artifact generation

## 14. Local/Docker Run Instructions

```powershell
# Add exact commands here
```

## 15. Sign-Off Checklist

- [ ] Agent can run successfully with Agent 1 `legacy_analysis_report.json`.
- [ ] Agent writes outputs under `workspace/{run_id}/output/...`.
- [ ] Agent updates only its owned `MMISGlobalState` artifact refs.
- [ ] Agent does not mutate orchestrator-owned state fields.
- [ ] Agent output paths match this document.
- [ ] Human Gateway can consume the documented specs.
