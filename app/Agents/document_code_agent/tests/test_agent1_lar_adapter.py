# filename: tests/test_agent1_lar_adapter.py

"""Regression coverage for newer nested Agent 1 LAR payloads."""
from __future__ import annotations

from document_code_agent.nodes.node1_validation import node1_validate_inputs
from document_code_agent.schemas.analysis_package import AnalysisPackage
from document_code_agent.schemas.migration_context import MigrationContextState


def test_from_raw_report_normalises_nested_agent1_lar_shape(tmp_path, monkeypatch):
    monkeypatch.setenv("DOC_AGENT_CHECKPOINT_DIR", str(tmp_path / "ck"))

    raw = {
        "provenance": {
            "schema_version": "1.0.0",
            "report_id": "lar_etl-repo-005_d45203",
            "generated_at_utc": "2026-07-01T06:22:32Z",
            "generated_by": {"agent_name": "analyse_code_agent"},
        },
        "repository_metadata": {
            "pipeline_id": "etl-repo-005",
            "source_location": "https://example.invalid/repo.git",
            "version_commit_details": {"commit_hash": "abc123"},
            "file_inventory": [
                {
                    "file_id": "file_001",
                    "relative_path": "Q1/m_q1.XML",
                    "language": "Informatica-XML",
                    "size_bytes": 100,
                    "sha256": "hash1",
                    "parser_used": "informatica",
                }
            ],
        },
        "schema_catalog": [
            {
                "table_name": "Q1",
                "column_count": 2,
                "primary_keys": ["CustomerId"],
                "pii_columns": ["CustomerId"],
                "columns": [{"name": "CustomerId", "data_type": "number"}],
            }
        ],
        "transformation_inventory": [
            {
                "transformation_id": "infa_step_001",
                "source_file_id": "file_001",
                "transformation_type": "AGGREGATE",
                "description": "Aggregate balance by gender",
                "inputs": ["Churn_Modelling2"],
                "outputs": ["Q1"],
                "filter_predicates": [{"raw": "Balance > 0"}],
                "join_conditions": [{"left_column": "CustomerId1", "right_column": "CustomerId"}],
                "aggregations": [{"function": "sum", "column": "Balance", "group_by": ["Gender"]}],
                "source_code_reference": {
                    "file": "file_001",
                    "start_line": 10,
                    "end_line": 30,
                },
                "confidence": "HIGH",
                "confidence_reason": "Parsed from Informatica XML",
            }
        ],
        "column_lineage": [
            {
                "source_table": "Churn_Modelling2",
                "source_column": "Balance",
                "target_table": "Q1",
                "target_column": "Sum_Balance",
                "transformation_applied": "SUM",
            }
        ],
        "table_lineage": {
            "graph_format": "node_link",
            "nodes": [
                {"table_name": "Churn_Modelling2", "role": "source"},
                {"table_name": "Q1", "role": "sink"},
            ],
            "edges": [
                {
                    "source_table": "Churn_Modelling2",
                    "target_table": "Q1",
                    "extraction_id": "infa_step_001",
                }
            ],
        },
        "execution_metadata": {
            "execution_sequence": ["infa_step_001"],
            "parallel_execution_steps": [["infa_step_001"]],
            "scheduling_information": {"frequency": "daily", "sla": 120},
        },
        "business_rules": [
            {
                "rule_id": "br_001",
                "rule_type": "aggregation",
                "description": "Balance is summed by gender.",
                "code_citation": {"file": "file_001", "line": 20},
                "confidence": "HIGH",
            }
        ],
        "data_quality_findings": {
            "null_checks": [
                {
                    "location": "Q1",
                    "pattern": "flat_file_null_marker",
                    "severity": "MEDIUM",
                    "note": "Null marker configured",
                }
            ]
        },
        "error_handling": {
            "session_recovery": [
                {
                    "location": "s_m_q1",
                    "pattern": "recovery_strategy",
                    "behaviour": "Fail task and continue workflow",
                }
            ]
        },
        "confidence_rollup": {
            "total_elements_identified": 10,
            "field_level_coverage_pct": 32.61,
            "threshold_pct": 90.0,
            "meets_threshold": False,
            "pipeline_overall_tier": "LOW",
        },
        "anti_patterns": {
            "detected": [
                {
                    "pattern": "non_deterministic_output",
                    "location": "file_001:20",
                    "severity": "MEDIUM",
                    "note": "Detected from Informatica attributes.",
                }
            ],
            "summary": {"total_detected": 1, "by_severity": {"MEDIUM": 1}},
        },
        "open_questions": {
            "ambiguous_business_rules": [
                {
                    "question_id": "oq_001",
                    "description": "Confirm grouping rule.",
                    "affected_code_reference": {"file_id": "file_001", "line": 20},
                }
            ]
        },
    }

    package = AnalysisPackage.from_raw_report(raw)

    assert package.pipeline_id == "etl-repo-005"
    assert package.report_id == "lar_etl-repo-005_d45203"
    assert package.repository_manifest[0].file_path == "Q1/m_q1.XML"
    assert package.schema_catalog[0].table == "Q1"
    assert package.transformation_metadata[0].step_id == "infa_step_001"
    assert package.transformation_metadata[0].filter_predicates == ["Balance > 0"]
    assert package.transformation_metadata[0].join_conditions == ["CustomerId1 = CustomerId"]
    assert package.transformation_metadata[0].aggregations == ["sum(Balance) GROUP BY Gender"]
    assert package.column_lineage[0].source_tables == ["Churn_Modelling2"]
    assert package.table_data_lineage[0].from_ == "Churn_Modelling2"
    assert package.execution_metadata.topological_order == ["infa_step_001"]
    assert package.coverage_metrics["meets_threshold"] is False
    assert package.anti_patterns_summary["total_detected"] == 1
    assert len(package.dq_metadata) == 1
    assert len(package.error_handling_metadata) == 1
    assert len(package.open_questions) == 1

    state = MigrationContextState(
        pipeline_id=package.pipeline_id,
        analysis_package=package,
    )
    node1_validate_inputs(state)
