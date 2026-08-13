from __future__ import annotations

import json
from pathlib import Path

from app.Agents.document_code_agent.config import settings
from app.Agents.document_code_agent.nodes.node2a_tech_deterministic import node2a_tech_deterministic
from app.Agents.document_code_agent.nodes.node5_versioned_output import node5_versioned_output
from app.Agents.document_code_agent.schemas.functional_spec import (
    BusinessConstraint,
    DataFlowNarrative,
    ExecutiveSummary,
)
from app.Agents.document_code_agent.schemas.migration_context import AgentPhaseStatus
from app.Agents.document_code_agent.schemas.technical_spec import DataQualityIssue, ErrorHandlingPatternOut


def _ready_for_output(state):
    node2a_tech_deterministic(state)
    state.technical_spec_draft.dq_issues = [
        DataQualityIssue(issue_id="DQ-001", severity="High", description="Synthetic DQ")
    ]
    state.technical_spec_draft.error_patterns = [
        ErrorHandlingPatternOut(pattern_id="EH-001", location="pipeline", behaviour="Retry")
    ]
    state.functional_spec_draft.executive_summary = ExecutiveSummary(
        pipeline_name="Daily Load",
        summary="Moves source data",
        business_purpose="Reporting",
    )
    state.functional_spec_draft.data_flow_narrative = DataFlowNarrative(
        narrative="Source to target",
        steps=["Extract", "Load"],
    )
    state.functional_spec_draft.constraints = [
        BusinessConstraint(
            constraint_id="BC-001",
            business_rule_id=state.analysis_package.business_rules[0].rule_id,
            description=state.analysis_package.business_rules[0].description,
        )
    ]
    return state


def test_node5_writes_specs_sidecar_checkpoint_and_trace_refs(sample_state) -> None:
    state = _ready_for_output(sample_state)

    result = node5_versioned_output(state)

    assert result.agent_phase_status == AgentPhaseStatus.AWAITING_APPROVAL
    assert Path(result.documentation.technical_specification).exists()
    assert Path(result.documentation.functional_specification).exists()
    assert Path(result.documentation.metadata_sidecar).exists()
    assert Path(result.documentation.technical_specification_json).exists()
    assert Path(result.documentation.functional_specification_json).exists()
    assert result.documentation.version_number == 1
    assert list(settings.checkpoint_dir.glob("*node5_done*.json"))


def test_node5_creates_next_version_when_v1_exists(sample_state) -> None:
    state = _ready_for_output(sample_state)
    pipeline_dir = settings.output_dir / state.pipeline_id
    (pipeline_dir / "v1").mkdir(parents=True)

    result = node5_versioned_output(state)

    assert result.documentation.version_number == 2
    assert Path(result.documentation.technical_specification).parent.name == "v2"


def test_node5_metadata_sidecar_contains_artifact_hashes(sample_state) -> None:
    state = _ready_for_output(sample_state)

    result = node5_versioned_output(state)
    sidecar = json.loads(Path(result.documentation.metadata_sidecar).read_text(encoding="utf-8"))

    assert sidecar["artifacts"]["technical_spec"]["sha256"]
    assert sidecar["artifacts"]["functional_spec"]["sha256"]
    assert sidecar["artifacts"]["technical_spec_json"]["sha256"]
    assert sidecar["artifacts"]["functional_spec_json"]["sha256"]


