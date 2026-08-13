# Historical Runbook: Integration Agent 2 With Docker

## Purpose

Use this runbook to start and test the historical MMIS high-level orchestrator Agent 2 branch with Agent 1, Agent 2, Human Gateway, and the macro review gateway foundation.

This is for the branch:

```text
integration/agent2-orchestrator
```

For the current Agent 1 + Agent 2 + Agent 3 branch, use `integration/agent3-orchestrator` and the current runbook:

```text
docs/create run.md
```

## 1. Checkout The Branch

```powershell
cd C:\Users\drgn\Product\ETL_Migration_Intelligence_System
git fetch origin
git checkout integration/agent2-orchestrator
git pull origin integration/agent2-orchestrator
```

If you are currently working on another branch, commit or stash your local changes before switching.

## 2. Start Docker Services

```powershell
docker compose up -d --build
docker compose ps
```

Expected services:

```text
mmis-api       Up   http://localhost:8000
mmis-phoenix   Up   http://localhost:6006
```

Open Swagger:

```text
http://localhost:8000/docs
```

Open Phoenix:

```text
http://localhost:6006
```

## 3. If Containers Are Already Running

Restart only the API:

```powershell
docker compose restart mmis-api
docker compose ps
```

View API logs:

```powershell
docker compose logs -f mmis-api
```

View Phoenix logs:

```powershell
docker compose logs -f phoenix
```

Stop everything:

```powershell
docker compose down
```

## 4. Run Orchestrator Validation

Run the orchestrator layer check inside Docker:

```powershell
docker compose run --rm mmis-api python scripts/check_orchestrator_layer.py
```

Expected result:

```text
All orchestrator layer checks passed.
```

Run focused tests:

```powershell
docker compose run --rm mmis-api python -m pytest tests/test_gate_routing_and_persistence.py tests/test_orchestrator_smoke.py -q
```

Expected result:

```text
13 passed
```

## 5. Automated Pipeline Endpoint Flow

This script calls the pipeline endpoints through the current Agent 1 -> Agent 2 -> Human Gateway flow.

```powershell
python scripts\run_pipeline_endpoint_flow.py --run-id etl-repo-005-agent2-docker-test --feedback-impact DOCUMENTATION --timeout 600
```

It exercises:

```text
POST /pipeline/start
GET  /pipeline/{run_id}/status
GET  /pipeline/{run_id}/hitl/current
POST /pipeline/{run_id}/hitl/classify-feedback
POST /pipeline/{run_id}/hitl/{gate_id}/decision
POST /pipeline/{run_id}/resume
```

Expected final behavior:

```text
Agent 1 runs.
Agent 2 runs.
Pipeline pauses at human_gateway.
Script submits DOCUMENTATION rework.
Resume routes back to agent_2.
Agent 2 regenerates v2 artifacts.
Pipeline pauses again at human_gateway.
```

## 6. Manual Swagger Test Payload

Use this with:

```text
POST /pipeline/start
```

```json
{
  "run_id": "etl-repo-005-agent2-manual-test",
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

Expected response status after Agent 1 and Agent 2:

```text
PENDING_REVIEW
```

Then call:

```text
GET /pipeline/etl-repo-005-agent2-manual-test/hitl/current
```

Expected:

```text
pending: true
gate_id: human_gateway
feedback_impacts: SOURCE_ANALYSIS, DOCUMENTATION
```

## 7. Submit Documentation Rework

Use this with:

```text
POST /pipeline/{run_id}/hitl/{gate_id}/decision
```

Path values:

```text
run_id = etl-repo-005-agent2-manual-test
gate_id = human_gateway
```

Payload:

```json
{
  "decision_type": "REWORK",
  "reviewer": "drgn",
  "feedback_impact": "DOCUMENTATION",
  "notes": "Documentation has to be reworked for this project.",
  "amendments": [
    {
      "artifact_ref": "workspace/etl-repo-005-agent2-manual-test/output/docs/document_code_agent/artifacts/etl-repo-005-agent2-manual-test/v1/functional_spec_v1.md",
      "section": "Functional specification",
      "field_path": null,
      "current_value": "Current documentation is incomplete.",
      "requested_value": "Regenerate the documentation with corrected project details.",
      "comment": "Reviewer requested documentation rework."
    }
  ]
}
```

Expected response:

```text
status: REWORK_REQUESTED
target_agent: agent_2
next_node: agent_2
next_action: call_resume
```

Then call:

```text
POST /pipeline/etl-repo-005-agent2-manual-test/resume
```

Expected:

```text
Agent 2 runs again.
New versioned artifacts are created.
technical_spec_ref points to the latest version.
functional_spec_ref points to the latest version.
metadata_sidecar_ref points to the latest version.
Pipeline returns to PENDING_REVIEW at human_gateway.
```

## 8. Artifact Locations

Agent 1 expected refs:

```text
workspace/{run_id}/output/docs/manifest/manifest.json
workspace/{run_id}/output/context/legacy_analysis_report.json
```

Agent 2 expected refs:

```text
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v1/technical_spec_v1.md
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v1/functional_spec_v1.md
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v1/metadata_sidecar.json
```

After rework, Agent 2 should point state refs to the latest version, for example:

```text
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v2/technical_spec_v2.md
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v2/functional_spec_v2.md
workspace/{run_id}/output/docs/document_code_agent/artifacts/{run_id}/v2/metadata_sidecar.json
```

Older versions remain in the workspace for audit/history. Downstream agents should read the latest artifact refs from global state.

## 9. Important Notes

- Do not commit `workspace/`.
- Do not commit `.env`.
- Swagger should expose only these HITL gate IDs:

```text
human_gateway
macro_review_gateway
```

- `macro_gate_3`, `macro_gate_4`, and `macro_gate_5` are internal compatibility aliases only.
- On the historical `integration/agent2-orchestrator` branch, the runnable scope intentionally ended after Agent 2 and the Human Gateway foundation.
- On the current `integration/agent3-orchestrator` branch, Agent 3 is integrated and Human Gateway approval followed by resume opens `macro_review_gateway` for `FUTURE_STATE` review.

## 10. Quick Troubleshooting

If Swagger is stale:

```powershell
docker compose restart mmis-api
```

If Docker is stuck:

```powershell
docker compose ps
docker compose logs --tail 100 mmis-api
docker rm -f mmis-api
docker compose up -d
```

If Phoenix is unavailable:

```powershell
docker compose ps
docker compose logs --tail 100 phoenix
docker compose restart phoenix
```

