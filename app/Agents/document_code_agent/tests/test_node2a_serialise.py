# filename: tests/test_node2a_serialise.py

"""Unit tests for Node 2a — Deterministic consume/serialise."""
from __future__ import annotations

from document_code_agent.nodes.node2a_tech_deterministic import (
    node2a_tech_deterministic,
)
from document_code_agent.schemas.migration_context import MigrationContextState


def test_node2a_serialises_schema(sample_state: MigrationContextState) -> None:
    result = node2a_tech_deterministic(sample_state)
    tables = {s.table for s in result.technical_spec_draft.schema_definitions}
    assert "staging.raw_transactions" in tables
    assert "reporting.txn_mart_monthly" in tables


def test_node2a_synthesises_lineage_when_absent(
    sample_state: MigrationContextState,
) -> None:
    """When column_lineage is empty, lineage should be synthesised from
    transformation_metadata so the spec has something to render."""
    sample_state.analysis_package.column_lineage = []
    result = node2a_tech_deterministic(sample_state)
    assert len(result.technical_spec_draft.lineage) > 0


def test_node2a_flags_low_confidence(sample_state: MigrationContextState) -> None:
    """step_003 has confidence=Low (0.4) so a flag should be produced."""
    result = node2a_tech_deterministic(sample_state)
    flag_ids = {f.element_id for f in result.technical_spec_draft.low_confidence_flags}
    assert "step_003" in flag_ids


def test_node2a_resolves_execution_order(sample_state: MigrationContextState) -> None:
    result = node2a_tech_deterministic(sample_state)
    order = result.technical_spec_draft.execution_order.order
    assert order == ["step_001", "step_002", "step_003", "step_004", "step_005"]
