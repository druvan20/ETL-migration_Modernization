# About Agent 1: Analyse Code Agent

## 1. Agent Identity

| Question | Answer |
|---|---|
| Agent number | 1 |
| Agent name | Analyse Code Agent |
| Owner/developer |  |
| Current status |  |
| Main responsibility in one sentence | Parse legacy ETL/code assets, perform source ingestion, extract lineage/metadata/business rules, and produce downstream analysis handoff artifacts. |

## 2. Orchestrator Entrypoint

```python
def run(state: MMISGlobalState) -> MMISGlobalState:
    ...
```

| Question | Answer |
|---|---|
| Do you already expose `run(state)`? |  |
| If yes, file path and function name |  |
| If no, what is the current callable/API entrypoint? | `POST /agents/analyse/run`? Please confirm. |
| Does your agent mutate the passed state or return a copied state? |  |

## 3. Inputs Needed From Global State

| State field read | Required or optional? | Why it is needed |
|---|---|---|
| `run_id` | Required | Workspace/run identity |
| `workspace_path` | Required | Where Agent 1 writes outputs |
| `target_config` | Required? | Source repo/path config, source system, include/exclude globs |
| `trace_context` | Optional | Observability/correlation |

## 4. Source Input Contract

Please confirm how the orchestrator should pass source input to Agent 1.

| Question | Answer |
|---|---|
| Should source input be read from `state.target_config`? | Yes / No |
| Required source fields |  |
| Optional source fields |  |
| Supported source types | local / git / github / cloud / other |
| Current reference source system | Informatica? Please confirm. |

Example shape to confirm or correct:

```json
{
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
```

## 5. Artifact Files Consumed

Agent 1 is the first pipeline agent and should not depend on upstream agent artifacts.

| Upstream artifact | Expected path or ref | Required or optional? | What fields/content do you use? |
|---|---|---|---|
| None | None | N/A | N/A |

## 6. Outputs Produced

List every file Agent 1 writes.

| Output artifact | Expected path | Format | Consumer |
|---|---|---|---|
| Ingestion/file manifest | `workspace/{run_id}/output/docs/manifest/manifest.json` | JSON | Orchestrator, human review, downstream lookup |
| Full analysis report | `workspace/{run_id}/output/docs/json/lar_<run_id>_<suffix>.json` | JSON | Debug/audit/human review |
| Human-readable analysis report | `workspace/{run_id}/output/docs/readme/lar_<run_id>_<suffix>.md` | Markdown | Human review |
| Open questions | `workspace/{run_id}/output/docs/readme/open_questions.md` | Markdown | Human review, Agent 2 |
| Migration context | `workspace/{run_id}/output/context/migration_context.json` | JSON | Downstream context |
| Legacy analysis handoff | `workspace/{run_id}/output/context/legacy_analysis_report.json` | JSON | Agent 2 and later agents |

## 7. Global State Fields Updated

| State field updated | Value/path written | Required for downstream? |
|---|---|---|
| `manifest_ref` | `workspace/{run_id}/output/docs/manifest/manifest.json` | Recommended |
| `analysis_report_ref` | `workspace/{run_id}/output/context/legacy_analysis_report.json` | Yes |

## 8. Workspace Requirements

| Question | Answer |
|---|---|
| Which workspace folders must exist before your agent runs? | `input`, `output/docs`, `output/context`? Please confirm. |
| Does your agent create any additional folders? |  |
| Does your agent need local temp/cache folders? |  |

## 9. Standalone API, If Any

| Question | Answer |
|---|---|
| Does your agent expose a standalone API endpoint? | Yes / No |
| Endpoint path | `POST /agents/analyse/run`? Please confirm. |
| Example request payload |  |
| Example successful response |  |

## 10. Success Criteria

- `legacy_analysis_report.json` is present and valid.
- `manifest.json` lists analyzed files and parser assignment.
- Parsed structures, transformations, lineage, business rules, confidence, and open questions are included where available.
- 

## 11. Failure And Blocking Cases

| Case | Expected behavior | Should orchestrator retry? |
|---|---|---|
| Source repo/path missing | Fail / Block? | Yes / No |
| No supported files found | Fail / Block? | Yes / No |
| Parser failure for one file | Partial success / Fail? | Yes / No |
| Low confidence findings | Continue with open questions / Block? | Yes / No |

## 12. Confidence, Review, And HITL Signals

| Question | Answer |
|---|---|
| Does your agent produce confidence scores? | Yes / No |
| Where are confidence scores stored? |  |
| What outputs should humans review? | Analysis report, open questions, low-confidence findings |
| What low-confidence items should downstream agents treat carefully? |  |

## 13. Downstream Contract

| Downstream consumer | File/ref they should use | Notes |
|---|---|---|
| Agent 2 | `state.analysis_report_ref` | Should consume `legacy_analysis_report.json` |
| Human Gateway | `state.analysis_report_ref`, `manifest_ref`, open questions |  |
| Agent 3/4/5 | `state.analysis_report_ref` or `migration_context.json` if needed | Confirm usage |

## 14. Responsibilities Boundary

Your agent owns:

- Source ingestion
- File discovery and parser routing
- Structural extraction
- Semantic enrichment
- Lineage graph construction
- Confidence scoring
- Analysis report generation
- Downstream handoff package generation

Your agent does not own:

- Technical/functional specification generation
- Future-state recommendation
- Target architecture generation
- PySpark/DAG/Terraform/test generation

## 15. Local/Docker Run Instructions

```powershell
# Add exact commands here
```

## 16. Sign-Off Checklist

- [ ] Agent can run successfully with the current reference Informatica XML input.
- [ ] Agent writes outputs under `workspace/{run_id}/output/...`.
- [ ] Agent updates only `manifest_ref` and `analysis_report_ref`.
- [ ] Agent does not mutate orchestrator-owned state fields.
- [ ] `legacy_analysis_report.json` is suitable for Agent 2.
- [ ] Any low-confidence findings are represented clearly for HITL/downstream use.
