from __future__ import annotations

import pytest

from app.Agents.document_code_agent.errors import StructuredValidationError
from app.Agents.document_code_agent.nodes.node1_validation import node1_validate_inputs
from app.Agents.document_code_agent.schemas.analysis_package import AnalysisPackage
from app.Agents.document_code_agent.schemas.migration_context import AgentPhaseStatus, MigrationContextState


def test_node1_accepts_valid_analysis_package(sample_state) -> None:
    result = node1_validate_inputs(sample_state)

    assert result is sample_state
    assert result.agent_phase_status == AgentPhaseStatus.VALIDATING
    assert result.errors == []


def test_node1_reports_missing_required_sections(malformed_report_dict) -> None:
    package = AnalysisPackage.from_raw_report(malformed_report_dict)
    state = MigrationContextState(pipeline_id=package.pipeline_id, analysis_package=package)

    with pytest.raises(StructuredValidationError) as exc_info:
        node1_validate_inputs(state)

    missing = set(exc_info.value.missing_fields)
    assert "validate_schema_catalog" in missing
    assert "validate_transformation_metadata" in missing
    assert "validate_confidence_scores" in missing
    assert state.agent_phase_status == AgentPhaseStatus.FAILED


def test_malformed_report_fails_pydantic_validation() -> None:
    with pytest.raises(Exception):
        AnalysisPackage.model_validate({"pipeline_id": "bad", "schema_catalog": "not-a-list"})


def test_legacy_report_shape_is_normalised(sample_report_dict) -> None:
    package = AnalysisPackage.from_raw_report(sample_report_dict)

    assert package.repository_manifest
    assert package.schema_catalog
    assert package.transformation_metadata
    assert package.dependency_graphs.nodes or package.dependency_graphs.edges


def test_review_only_lar_derives_documentable_package() -> None:
    raw = {
        "pipeline_id": "review_only_pipeline",
        "legacy_sources": [
            {
                "file_id": "file_001",
                "file_path": "pipeline.yaml",
                "language": "YAML",
                "size_bytes": 120,
            }
        ],
        "schema_inventory": [],
        "transformation_steps": [],
        "data_lineage": {"nodes": [], "edges": []},
        "execution_metadata": {"frequency": None, "topological_order": []},
        "business_rules": [],
        "low_confidence_business_rules": [
            {
                "rule_id": "br_schedule",
                "description": "The pipeline is scheduled with a fixed cron expression.",
                "rule_type": "MAGIC_NUMBER",
                "source_ref": "file_001#L3",
                "citation": {
                    "file_id": "file_001",
                    "line": 3,
                    "snippet": 'schedule: "0 2 * * *"',
                },
                "confidence": "Low",
                "flagged_for_review": True,
                "inferred_intent": "Confirm the daily batch timing.",
            }
        ],
        "open_questions": [
            {
                "question_id": "oq_br_schedule",
                "description": "Confirm whether this schedule is still correct.",
                "affected_code_reference": {"file_id": "file_001", "line": 3},
            }
        ],
    }

    package = AnalysisPackage.from_raw_report(raw)

    assert package.schema_catalog
    assert package.schema_catalog[0].table == "pipeline.yaml"
    assert package.transformation_metadata[0].step_id == "derived_br_schedule"
    assert package.transformation_metadata[0].source_file_id == "file_001"
    assert package.business_rules[0].flagged_for_review is True
    assert package.dependency_graphs.nodes
    assert package.dependency_graphs.edges
    assert "br_schedule" in package.confidence_scores
    assert "derived_br_schedule" in package.confidence_scores
    assert [question.question_id for question in package.open_questions] == ["oq_br_schedule"]

    state = MigrationContextState(pipeline_id=package.pipeline_id, analysis_package=package)
    node1_validate_inputs(state)
