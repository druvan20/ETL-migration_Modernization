# filename: tests/test_llm_payloads.py

"""Regression tests for context-safe LLM payload builders."""
from __future__ import annotations

import json

from document_code_agent.nodes.llm_payloads import (
    MAX_BUSINESS_RULES,
    MAX_SEMANTIC_ITEMS,
    compact_business_rules,
    compact_semantic_findings,
)
from document_code_agent.nodes.node4_cross_validation import (
    check2_business_rule_coverage,
)
from document_code_agent.schemas.analysis_package import AnalysisPackage, BusinessRule
from document_code_agent.schemas.functional_spec import BusinessConstraint
from document_code_agent.schemas.migration_context import MigrationContextState


def test_functional_llm_payloads_are_bounded_for_large_agent1_reports():
    package = AnalysisPackage(
        pipeline_id="large_pipeline",
        business_rules=[
            BusinessRule(
                rule_id=f"br_{idx:04d}",
                description="Rule " + ("x" * 500),
                confidence="High",
                flagged_for_review=idx % 10 == 0,
            )
            for idx in range(300)
        ],
        semantic_findings={
            "findings": [
                {"description": "Finding " + ("y" * 500)}
                for _ in range(500)
            ]
        },
    )
    state = MigrationContextState(pipeline_id=package.pipeline_id, analysis_package=package)

    rules_payload = compact_business_rules(state)
    semantic_payload = compact_semantic_findings(state)

    assert len(rules_payload) == MAX_BUSINESS_RULES
    assert len(semantic_payload["summary"]["findings"]) == MAX_SEMANTIC_ITEMS + 1
    assert json.dumps(rules_payload, default=str)
    assert json.dumps(semantic_payload, default=str)


def test_business_rule_coverage_uses_compacted_threshold_for_large_reports():
    package = AnalysisPackage(
        pipeline_id="large_pipeline",
        business_rules=[
            BusinessRule(rule_id=f"br_{idx:04d}", description="Rule", confidence="High")
            for idx in range(872)
        ],
    )
    state = MigrationContextState(pipeline_id=package.pipeline_id, analysis_package=package)
    state.functional_spec_draft.constraints = [
        BusinessConstraint(
            constraint_id=f"BC-{idx:03d}",
            business_rule_id=f"br_{idx:04d}",
            description="Constraint",
        )
        for idx in range(MAX_BUSINESS_RULES)
    ]

    outcome = check2_business_rule_coverage(state)

    assert outcome.passed is True
