from __future__ import annotations

from app.Agents.analyse_code_agent.stages.stage_7_output import _rollup


def test_rollup_uses_contract_coverage_for_phase_1_readiness():
    scored = [
        {
            "element_type": "source",
            "confidence": {"tier": "HIGH", "score": 1.0},
        },
        {
            "element_type": "target",
            "confidence": {"tier": "HIGH", "score": 1.0},
        },
        {
            "element_type": "business_rule",
            "confidence": {"tier": "LOW", "score": 0.4},
        },
        {
            "element_type": "business_rule",
            "confidence": {"tier": "LOW", "score": 0.4},
        },
    ]

    rollup = _rollup(scored)

    assert rollup.field_level_coverage_pct == 100.0
    assert rollup.meets_threshold is True
    assert rollup.pipeline_overall_tier == "HIGH"
    assert rollup.coverage_metrics["all_extractions_high_ratio"] == 0.5
    assert rollup.coverage_metrics["semantic_review_backlog"]["total_low_confidence"] == 2
