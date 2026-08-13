from __future__ import annotations

from types import SimpleNamespace

from app.Agents.analyse_code_agent.agent import _analysis_gate


def _report(
    *,
    coverage: float = 100.0,
    threshold: float = 90.0,
    tier: str = "HIGH",
    meets_threshold: bool = True,
    low_business_rules: int = 0,
) -> SimpleNamespace:
    return SimpleNamespace(
        confidence_rollup=SimpleNamespace(
            field_level_coverage_pct=coverage,
            threshold_pct=threshold,
            pipeline_overall_tier=tier,
            meets_threshold=meets_threshold,
            coverage_metrics={
                "semantic_review_backlog": {
                    "business_rule": {"LOW": low_business_rules},
                },
            },
        ),
    )


def test_analysis_gate_accepts_high_confidence_report() -> None:
    gate = _analysis_gate(_report())

    assert gate["meets_acceptance_gate"] is True
    assert gate["status"] == "ACCEPTED"
    assert gate["blockers"] == []


def test_analysis_gate_pends_review_for_low_coverage() -> None:
    gate = _analysis_gate(_report(coverage=60.0, meets_threshold=False))

    assert gate["meets_acceptance_gate"] is False
    assert gate["status"] == "PENDING_REVIEW"
    assert gate["blockers"] == ["Field-level coverage is 60.0% below required 90.0%."]


def test_analysis_gate_pends_review_for_low_tier() -> None:
    gate = _analysis_gate(_report(tier="LOW"))

    assert gate["meets_acceptance_gate"] is False
    assert gate["status"] == "PENDING_REVIEW"
    assert "Pipeline overall tier is LOW." in gate["blockers"]


def test_analysis_gate_surfaces_semantic_review_backlog_items() -> None:
    gate = _analysis_gate(_report(low_business_rules=7))

    assert gate["status"] == "ACCEPTED"
    assert gate["review_items"] == [
        "7 low-confidence business-rule candidates remain in the semantic review backlog.",
    ]
