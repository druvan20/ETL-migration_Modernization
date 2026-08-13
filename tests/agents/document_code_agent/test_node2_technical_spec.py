from __future__ import annotations

from importlib import import_module

from app.Agents.document_code_agent.nodes import node2b_tech_llm
from app.Agents.document_code_agent.nodes.node2a_tech_deterministic import node2a_tech_deterministic
from app.Agents.document_code_agent.schemas.technical_spec import (
    DataQualityIssue,
    ErrorHandlingPatternOut,
    PseudocodeBlock,
)


node2b_module = import_module("app.Agents.document_code_agent.nodes.node2b_tech_llm")


def test_node2a_populates_deterministic_technical_spec_fields(sample_state) -> None:
    result = node2a_tech_deterministic(sample_state)

    assert result.technical_spec_draft.schema_definitions
    assert result.technical_spec_draft.lineage
    assert result.technical_spec_draft.execution_order.order
    assert result.technical_spec_draft.low_confidence_flags


def test_node2a_synthesises_lineage_when_column_lineage_is_missing(sample_state) -> None:
    sample_state.analysis_package.column_lineage = []

    result = node2a_tech_deterministic(sample_state)

    assert result.technical_spec_draft.lineage
    assert any(row.target_column == "*" for row in result.technical_spec_draft.lineage)


def test_node2b_uses_mocked_parallel_llm_results(monkeypatch, sample_state) -> None:
    async def fake_parallel(_state, targets):
        assert targets == {"pseudocode", "dq_issues", "error_patterns"}
        return {
            "pseudocode": [PseudocodeBlock(step_id="step_001", code="load source")],
            "dq_issues": [
                DataQualityIssue(
                    issue_id="DQ-001",
                    severity="High",
                    description="Reject null customer ids",
                ),
            ],
            "error_patterns": [
                ErrorHandlingPatternOut(
                    pattern_id="EH-001",
                    location="pipeline",
                    behaviour="Retry on transient failure",
                ),
            ],
        }

    monkeypatch.setattr(node2b_module, "_run_parallel", fake_parallel)

    result = node2b_tech_llm(sample_state)

    assert result.technical_spec_draft.pseudocode[0].step_id == "step_001"
    assert result.technical_spec_draft.dq_issues[0].issue_id == "DQ-001"
    assert result.technical_spec_draft.error_patterns[0].pattern_id == "EH-001"


def test_node2b_normalises_null_or_sparse_llm_payloads() -> None:
    issue = node2b_module._normalise_dq_issue({"issue": None, "severity": None}, 1)
    error = node2b_module._normalise_error_pattern({"behaviour": None}, 1)

    assert issue.issue_id == "DQ-AUTO-001"
    assert issue.description
    assert error.pattern_id == "EH-001"
    assert error.behaviour


def test_technical_spec_contains_traceability_source_fields(sample_state) -> None:
    result = node2a_tech_deterministic(sample_state)

    assert all(row.via_step for row in result.technical_spec_draft.lineage)
    assert result.technical_spec_draft.execution_order.order == [
        step.step_id for step in result.analysis_package.transformation_metadata
    ]
