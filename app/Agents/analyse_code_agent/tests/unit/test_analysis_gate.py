from __future__ import annotations

from types import SimpleNamespace

from app.Agents.analyse_code_agent.agent import _analysis_gate
from app.Agents.analyse_code_agent.api.routes import _analysis_gate_errors
from app.Agents.analyse_code_agent.stages.stage_7_output.context_writer import (
    _acceptance_gate,
)
from app.mmis_global_state import MMISGlobalState, RunStatus


def _report(
    coverage: float = 31.75,
    threshold: float = 90.0,
    tier: str = "LOW",
    low_count: int = 898,
    meets_threshold: bool = False,
):
    return SimpleNamespace(
        confidence_rollup=SimpleNamespace(
            field_level_coverage_pct=coverage,
            threshold_pct=threshold,
            pipeline_overall_tier=tier,
            meets_threshold=meets_threshold,
            coverage_metrics={
                "tier_counts": {"LOW": low_count},
                "semantic_review_backlog": {
                    "business_rule": {"HIGH": 0, "MEDIUM": 13, "LOW": low_count}
                },
            },
        )
    )


def test_analysis_gate_blocks_low_coverage_low_tier_reports():
    gate = _analysis_gate(_report())

    assert gate["meets_acceptance_gate"] is False
    assert gate["status"] == "PENDING_REVIEW"
    assert "Pipeline overall tier is LOW." in gate["blockers"]
    assert "898 low-confidence business-rule candidates remain in the semantic review backlog." in gate["review_items"]


def test_route_errors_warn_downstream_when_gate_fails():
    state = MMISGlobalState(run_id="etl-repo-005", status=RunStatus.PENDING_REVIEW)
    state.target_config["analysis_gate"] = _analysis_gate(_report())

    errors = _analysis_gate_errors(state)

    assert errors[0].startswith("Phase 1 acceptance gate failed")
    assert any("clean ground truth" in error for error in errors)


def test_context_acceptance_gate_blocks_downstream_ground_truth():
    gate = _acceptance_gate(_report())

    assert gate["status"] == "BLOCKED"
    assert gate["meets_acceptance_gate"] is False
    assert gate["downstream_ground_truth"] is False


def test_acceptance_gate_passes_contract_coverage_with_semantic_backlog():
    report = _report(
        coverage=100.0,
        tier="HIGH",
        low_count=860,
        meets_threshold=True,
    )

    agent_gate = _analysis_gate(report)
    context_gate = _acceptance_gate(report)

    assert agent_gate["meets_acceptance_gate"] is True
    assert agent_gate["status"] == "ACCEPTED"
    assert agent_gate["blockers"] == []
    assert "860 low-confidence business-rule candidates remain in the semantic review backlog." in agent_gate["review_items"]
    assert context_gate["downstream_ground_truth"] is True
