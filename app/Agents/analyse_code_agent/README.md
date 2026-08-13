# Agent 1 — Analyse Code Agent

The first agent in the MMIS pipeline. Reads legacy ETL source files, extracts
their structure and semantics, and produces a `LegacyCodeAnalysisReport` for
the Document Code Agent (Agent 2) to consume.

## Architecture (7 stages)

1. **Ingestion** — read-only copy of source into isolated workspace
2. **Routing** — file → parser dispatch
3. **Structural Extraction** — deterministic parsing (sqlglot, ast, lxml)
4. **Semantic Enrichment** — LLM extraction of business rules + magic numbers
   with mandatory citation verification + second-pass guard
5. **Graph Construction** — table lineage + script dependency DAGs
6. **Confidence Scoring** — `score = E × V × C` → HIGH / MEDIUM / LOW
7. **Output Assembly** — Pydantic strict validation, JSON + Markdown emit

## Running locally

```bash
docker compose up --build
curl -X POST http://localhost:8000/agents/analyse/run \
  -H "Content-Type: application/json" \
  -d '{
        "run_id": "demo_001",
        "source": {"type": "local", "path": "/app/workspace/demo_001/input"},
        "pipeline_name": "demo_pipeline",
        "source_system": "SQLServer"
      }'
