from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.Agents.etl_developer_agent.models import Agent5InputBundle, BuildContract, LLMConfig, RunPaths, UploadedMockFile


def sample_agent5_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "pipeline_id": "claims_pipeline",
        "pipeline_name": "Claims Pipeline",
        "target_stack": {
            "runtime": "pyspark",
            "orchestrator": "airflow",
            "storage": "gcs",
            "warehouse": "bigquery",
            "iac": "terraform",
        },
        "source": {"tables": [{"name": "claims_src"}]},
        "target": {"tables": [{"name": "claims_curated"}]},
        "transformations": [
            {
                "name": "paid_claims",
                "source_tables": ["claims_src"],
                "source_columns": ["CLAIM_ID", "STATUS", "AMOUNT"],
                "pseudocode": "Filter STATUS = PAID and sum AMOUNT by CLAIM_ID",
                "target_outputs": ["claims_curated"],
            }
        ],
        "quality_rules": [{"name": "claim_id_not_null", "column": "CLAIM_ID", "rule": "not_null"}],
        "orchestration": {"schedule": "@daily", "retries": 2},
        "infrastructure": {
            "project_id": "demo-project",
            "region": "us-central1",
            "gcs_buckets": {
                "raw": "claims-raw",
                "processed": "claims-processed",
                "code": "claims-code",
                "temp": "claims-temp",
            },
            "bigquery_dataset": "claims_curated",
        },
        "sample_data": [{"CLAIM_ID": "C1", "STATUS": "PAID", "AMOUNT": 100}],
        "pipelines": [sample_pipeline()],
    }
    payload.update(overrides)
    return payload


def sample_pipeline(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "pipeline_id": "claims_pipeline",
        "pipeline_name": "Claims Pipeline",
        "source_job_name": "legacy_claims_job",
        "target_outputs": ["claims_curated"],
        "acceptance_criteria": ["Only paid claims are published."],
        "migration_ir": {
            "sources": [
                {
                    "source": "claims_src",
                    "columns": [
                        {"name": "CLAIM_ID", "type": "string"},
                        {"name": "STATUS", "type": "string"},
                        {"name": "AMOUNT", "type": "double"},
                    ],
                }
            ],
            "targets": [
                {
                    "name": "claims_curated",
                    "columns": [
                        {"name": "CLAIM_ID", "type": "string", "source": "CLAIM_ID"},
                        {"name": "AMOUNT", "type": "double", "source": "AMOUNT"},
                    ],
                }
            ],
            "operations": [
                {"type": "read", "source": "claims_src"},
                {"type": "filter", "condition": {"column": "STATUS", "operator": "=", "value": "PAID"}},
                {"type": "write", "target": "claims_curated"},
            ],
        },
    }
    payload.update(overrides)
    return payload


def sample_input_bundle(**overrides: Any) -> Agent5InputBundle:
    return Agent5InputBundle.model_validate(sample_agent5_payload(**overrides))


def sample_uploaded_file(filename: str = "agent5_input.json", **overrides: Any) -> UploadedMockFile:
    return UploadedMockFile(filename=filename, content=json.dumps(sample_agent5_payload(**overrides)).encode("utf-8"))


def sample_build_contract(output_root: str | Path = "output", **overrides: Any) -> BuildContract:
    payload = sample_agent5_payload()
    contract_payload: dict[str, Any] = {
        "run_id": "run-001",
        "pipeline_id": "claims_pipeline",
        "pipeline_name": "Claims Pipeline",
        "dag_id": "claims_pipeline_dag",
        "pyspark_job_file": "claims_pipeline_job.py",
        "dag_file": "claims_pipeline_dag.py",
        "test_file": "test_claims_pipeline_transformations.py",
        "terraform_files": ["main.tf", "variables.tf"],
        "output_root": Path(output_root).as_posix() if isinstance(output_root, Path) else str(output_root),
        "schedule": "@daily",
        "retries": 2,
        "target_stack": payload["target_stack"],
        "source": payload["source"],
        "target": payload["target"],
        "transformations": payload["transformations"],
        "quality_rules": payload["quality_rules"],
        "infrastructure": payload["infrastructure"],
        "sample_data": payload["sample_data"],
        "pipelines": payload["pipelines"],
        "llm_config": LLMConfig(enabled=False, provider="template", model="template", repair_attempts=1),
    }
    contract_payload.update(overrides)
    return BuildContract.model_validate(contract_payload)


def sample_run_paths(tmp_path: Path, run_id: str = "run-001") -> RunPaths:
    run_root = tmp_path / run_id
    paths = RunPaths(
        run_root=run_root,
        input_dir=run_root / "input",
        output_dir=run_root / "output",
        dags_dir=run_root / "output" / "dags",
        docs_json_dir=run_root / "output" / "docs" / "json",
        docs_readme_dir=run_root / "output" / "docs" / "readme",
        manifest_dir=run_root / "output" / "manifest",
        pyspark_dir=run_root / "output" / "pyspark",
        terraform_dir=run_root / "output" / "terraform",
        tests_dir=run_root / "output" / "tests",
    )
    for path in paths.model_dump().values():
        if isinstance(path, Path):
            path.mkdir(parents=True, exist_ok=True)
    return paths