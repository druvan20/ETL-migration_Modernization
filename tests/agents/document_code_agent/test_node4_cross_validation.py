from __future__ import annotations

import pytest

from app.Agents.document_code_agent.config import settings
from app.Agents.document_code_agent.errors import CrossValidationError
from app.Agents.document_code_agent.nodes.node2a_tech_deterministic import node2a_tech_deterministic
from app.Agents.document_code_agent.nodes.node4_cross_validation import node4_cross_validation
from app.Agents.document_code_agent.schemas.functional_spec import BusinessConstraint
from app.Agents.document_code_agent.schemas.migration_context import AgentPhaseStatus
from app.Agents.document_code_agent.schemas.technical_spec import DataQualityIssue, ErrorHandlingPatternOut


def _make_cross_validation_ready(state):
    node2a_tech_deterministic(state)
    state.functional_spec_draft.constraints = [
        BusinessConstraint(
            constraint_id=f"BC-{index:03d}",
            business_rule_id=rule.rule_id,
            description=rule.description,
        )
        for index, rule in enumerate(state.analysis_package.business_rules, start=1)
    ]
    state.technical_spec_draft.dq_issues = [
        DataQualityIssue(issue_id="DQ-001", severity="High", description="Synthetic DQ")
    ]
    state.technical_spec_draft.error_patterns = [
        ErrorHandlingPatternOut(pattern_id="EH-001", location="pipeline", behaviour="Retry")
    ]
    return state


def test_node4_passes_when_no_blocking_issues(sample_state) -> None:
    state = _make_cross_validation_ready(sample_state)

    result = node4_cross_validation(state)

    assert result.patch_targets == []
    assert all(check.passed for check in result.cross_validation_results)


def test_node4_generates_patch_targets_for_blocking_issues(sample_state) -> None:
    state = _make_cross_validation_ready(sample_state)
    state.technical_spec_draft.schema_definitions = []

    result = node4_cross_validation(state)

    assert "node2a:schema_definitions" in result.patch_targets
    assert result.agent_phase_status == AgentPhaseStatus.PATCHING


def test_node4_exhausts_patch_retries(monkeypatch, sample_state) -> None:
    monkeypatch.setattr(settings, "max_patch_attempts", 1)
    state = _make_cross_validation_ready(sample_state)
    state.technical_spec_draft.schema_definitions = []

    node4_cross_validation(state)

    with pytest.raises(CrossValidationError):
        node4_cross_validation(state)
    assert state.agent_phase_status == AgentPhaseStatus.FAILED


def test_node4_recovers_after_patch(sample_state) -> None:
    state = _make_cross_validation_ready(sample_state)
    original_schema = state.technical_spec_draft.schema_definitions
    state.technical_spec_draft.schema_definitions = []

    node4_cross_validation(state)
    assert state.patch_targets

    state.technical_spec_draft.schema_definitions = original_schema
    node4_cross_validation(state)

    assert state.patch_targets == []
    assert all(check.passed for check in state.cross_validation_results)
