# filename: tests/test_node1_validation.py

"""Unit tests for Node 1 — Input Validation."""
from __future__ import annotations

import pytest

from document_code_agent.errors import StructuredValidationError
from document_code_agent.nodes.node1_validation import node1_validate_inputs
from document_code_agent.schemas.analysis_package import AnalysisPackage
from document_code_agent.schemas.migration_context import (
    AgentPhaseStatus,
    MigrationContextState,
)


def test_node1_happy_path(sample_state: MigrationContextState) -> None:
    """A fully-populated analysis_package should pass all 12 checks."""
    result = node1_validate_inputs(sample_state)
    assert result.agent_phase_status == AgentPhaseStatus.VALIDATING
    assert result.analysis_package.pipeline_id == "legacy_retail_txn_agg"


def test_node1_missing_transformations_fails() -> None:
    """An analysis_package with no transformations should fail validation."""
    empty_ap = AnalysisPackage(
        pipeline_id="empty_pipeline",
        repository_manifest=[
            {"file_id": "x", "file_path": "x.sql", "language": "tsql"}
        ],
        schema_catalog=[{"table": "t"}],
        confidence_scores={"x": 0.9},
    )
    state = MigrationContextState(
        pipeline_id="empty_pipeline",
        analysis_package=empty_ap,
    )
    with pytest.raises(StructuredValidationError) as exc_info:
        node1_validate_inputs(state)
    assert "validate_transformation_metadata" in exc_info.value.missing_fields


def test_node1_empty_schema_fails() -> None:
    empty_ap = AnalysisPackage(
        pipeline_id="empty_pipeline",
        repository_manifest=[
            {"file_id": "x", "file_path": "x.sql", "language": "tsql"}
        ],
        confidence_scores={"x": 0.9},
        transformation_metadata=[
            {"step_id": "s1", "description": "d", "operation_type": "extract"}
        ],
    )
    state = MigrationContextState(
        pipeline_id="empty_pipeline",
        analysis_package=empty_ap,
    )
    with pytest.raises(StructuredValidationError) as exc_info:
        node1_validate_inputs(state)
    assert "validate_schema_catalog" in exc_info.value.missing_fields
