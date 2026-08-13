# About Agent 5: ETL Developer Agent

## 1. Agent Identity

| Question | Answer |
|---|---|
| Agent number | 5 |
| Agent name | ETL Developer Agent |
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
| `functional_spec_ref` | Required? | Functional requirements |
| `future_state_brief_ref` | Required? | Target direction |
| `migration_plan_ref` | Required | Migration plan from Agent 4 |
| `build_spec_ref` | Required | Build instructions from Agent 4 |

## 4. Artifact Files Consumed

| Upstream artifact | Expected path or ref | Required or optional? | What fields/content do you use? |
|---|---|---|---|
| Agent 4 build spec | `state.build_spec_ref` | Required |  |
| Agent 4 migration plan | `state.migration_plan_ref` | Required |  |

## 5. Outputs Produced

| Output artifact | Expected path | Format | Consumer |
|---|---|---|---|
| PySpark jobs |  | Python | Macro Gate 5 / deployment |
| Airflow DAGs |  | Python | Macro Gate 5 / deployment |
| Terraform modules |  | HCL | Macro Gate 5 / deployment |
| Tests |  | Python / SQL / Other | Macro Gate 5 / CI |
| Final artifacts manifest |  | JSON | Orchestrator / Macro Gate 5 |

## 6. Global State Fields Updated

| State field updated | Value/path written | Required for downstream? |
|---|---|---|
| `final_artifacts_ref` |  | Yes |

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
| Missing `build_spec_ref` |  |  |
| Unsupported target service | Fail / Block / Micro-HITL? |  |

## 11. Confidence, Review, And HITL Signals

| Question | Answer |
|---|---|
| Does your agent produce confidence scores? |  |
| Where are confidence scores stored? |  |
| What outputs should humans review? | Generated code, Terraform, tests, final manifest |
| What low-confidence items should downstream users treat carefully? |  |

## 12. Downstream Contract

| Downstream consumer | File/ref they should use | Notes |
|---|---|---|
| Macro Gate 5 | `final_artifacts_ref` |  |
| Deployment/CI | `final_artifacts_ref` |  |

## 13. Responsibilities Boundary

Your agent owns:

- PySpark generation
- DAG generation
- Terraform generation
- Test generation
- Final artifacts manifest

Your agent does not own:

- Legacy parsing
- Documentation generation
- Future-state design
- Architecture decision ownership

## 14. Local/Docker Run Instructions

```powershell
# Add exact commands here
```

## 15. Sign-Off Checklist

- [ ] Agent can run successfully with Agent 4 `build_spec_ref`.
- [ ] Agent writes outputs under `workspace/{run_id}/output/...`.
- [ ] Agent updates only `final_artifacts_ref`.
- [ ] Agent does not mutate orchestrator-owned state fields.
- [ ] Macro Gate 5 can review final generated artifacts.
