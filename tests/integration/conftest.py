from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def integration_workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    return workspace


@pytest.fixture
def agent1_analysis_report() -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "report_id": "analysis-contract-001",
        "pipeline_id": "claims_pipeline",
        "pipeline_name": "Claims Pipeline",
        "generated_at_utc": "2026-01-01T00:00:00Z",
        "generated_by": {
            "agent_name": "analyse_code_agent",
            "agent_version": "unit-test",
            "llm_backbone": None,
        },
        "source_ingestion": {
            "source_root": "legacy/claims",
            "commit_sha": "abc123",
            "files_scanned": 1,
            "files_parsed_successfully": 1,
            "files_failed": 0,
        },
        "legacy_sources": [
            {
                "file_id": "claims_sql",
                "file_path": "jobs/claims.sql",
                "language": "sql",
                "size_bytes": 128,
                "checksum_sha256": "0" * 64,
                "parser_used": "sql",
            }
        ],
        "repository_metadata": {
            "file_inventory": [
                {
                    "file_id": "claims_sql",
                    "file_path": "jobs/claims.sql",
                    "language": "sql",
                    "size_bytes": 128,
                    "checksum_sha256": "0" * 64,
                    "parser_used": "sql",
                }
            ]
        },
        "transformation_steps": [
            {
                "step_id": "step_filter_paid",
                "segment_id": "segment_claims",
                "source_file_id": "claims_sql",
                "description": "Filter paid claims",
                "operation_type": "filter",
                "source_tables": ["claims_src"],
                "target_tables": ["claims_curated"],
                "filter_predicates": ["STATUS = 'PAID'"],
                "join_conditions": [],
                "aggregations": [],
                "pseudocode": "Keep only paid claims.",
                "evidence": {
                    "source_ref": "jobs/claims.sql#L1-L20",
                    "line_range": [1, 20],
                    "confidence": "High",
                    "confidence_reason": "Predicate parsed from SQL.",
                },
                "anti_patterns_detected": [],
            }
        ],
        "business_rules": [
            {
                "rule_id": "BR-001",
                "description": "Only paid claims are published.",
                "extraction_method": "ast_predicate_analysis",
                "source_ref": "jobs/claims.sql#L4",
                "confidence": "High",
                "flagged_for_review": False,
            }
        ],
        "schema_inventory": [
            {
                "table": "claims_src",
                "column_count": 3,
                "row_count_estimate": 100,
                "row_count_peak": 500,
                "key_columns": ["CLAIM_ID"],
                "pii_columns": [],
            }
        ],
        "schema_definitions": [
            {
                "table": "claims_src",
                "columns": [
                    {"name": "CLAIM_ID", "type": "string"},
                    {"name": "STATUS", "type": "string"},
                    {"name": "AMOUNT", "type": "decimal"},
                ],
            }
        ],
        "execution_metadata": {
            "frequency": "daily",
            "avg_runtime_minutes": 12.5,
            "p99_runtime_minutes": 20.0,
            "sla_minutes": 60.0,
            "concurrency_observed": 1,
            "evidence_source": "scheduler",
        },
        "anti_patterns_summary": {
            "total_detected": 0,
            "by_severity": {},
        },
        "coverage_metrics": {
            "total_elements_identified": 3,
            "elements_with_high_confidence": 3,
            "elements_with_medium_confidence": 0,
            "elements_with_low_confidence": 0,
            "field_level_coverage_pct": 100.0,
            "meets_threshold": True,
            "threshold_pct": 80.0,
        },
    }


@pytest.fixture
def agent2_technical_spec() -> dict[str, Any]:
    return {
        "schema_definitions": [
            {
                "table": "claims_src",
                "columns": [
                    {"name": "CLAIM_ID", "type": "string"},
                    {"name": "STATUS", "type": "string"},
                    {"name": "AMOUNT", "type": "decimal"},
                ],
            }
        ],
        "lineage": [
            {
                "source": "claims_src",
                "target": "claims_curated",
                "columns": ["CLAIM_ID", "AMOUNT"],
            }
        ],
        "dq_issues": [],
    }


@pytest.fixture
def agent2_functional_spec() -> dict[str, Any]:
    return {
        "constraints": ["Publish only paid claims."],
        "acceptance_criteria": ["Target row counts reconcile to paid source claims."],
        "business_rules": [{"rule_id": "BR-001", "description": "Only paid claims are published."}],
    }


@pytest.fixture
def agent3_future_state_brief() -> dict[str, Any]:
    return {
        "target_services": ["Dataproc Serverless", "BigQuery", "Cloud Composer"],
        "target_options_ranked": [
            {
                "rank": 1,
                "target_platform": "gcp",
                "services": ["Dataproc Serverless", "BigQuery"],
                "rationale": "Matches Spark and warehouse target.",
            }
        ],
        "recommended_architecture_inputs": {
            "runtime": "pyspark",
            "orchestrator": "airflow",
            "warehouse": "bigquery",
        },
        "migration_risks": [
            {"risk": "Schema drift", "mitigation": "Add reconciliation checks."}
        ],
        "non_functional_targets": {
            "sla_minutes": 60,
            "data_quality": "row-count reconciliation",
        },
    }


def write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def write_text(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
