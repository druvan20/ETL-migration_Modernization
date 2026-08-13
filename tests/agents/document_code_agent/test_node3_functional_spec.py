from __future__ import annotations

from importlib import import_module

from app.Agents.document_code_agent.schemas.functional_spec import (
    BusinessConstraint,
    DQRiskSummary,
    DataFlowNarrative,
    ExecutiveSummary,
    GlossaryEntry,
    MermaidDiagram,
    PipelineOwnership,
)


node3a_module = import_module("app.Agents.document_code_agent.nodes.node3a_func_sequential")
node3b_module = import_module("app.Agents.document_code_agent.nodes.node3b_func_parallel")


class FakeClient:
    token_meter = type("Meter", (), {"totals": {"input_tokens": 1, "output_tokens": 2}})()

    def call_json(self, function_name, *_args, **_kwargs):
        assert function_name == "generate_executive_summary"
        return {
            "pipeline_name": "Daily Load",
            "summary": "Moves source data into reporting tables.",
            "business_purpose": "Reporting",
            "primary_consumers": ["Finance"],
        }


def test_node3a_generates_executive_summary_with_mocked_llm(monkeypatch, sample_state) -> None:
    monkeypatch.setattr(node3a_module, "get_openai_client", lambda: FakeClient())

    result = node3a_module.node3a_func_sequential(sample_state)

    assert result.functional_spec_draft.executive_summary.pipeline_name == "Daily Load"
    assert result.token_usage_total == {"input_tokens": 1, "output_tokens": 2}


def test_node3b_uses_mocked_parallel_enrichment(monkeypatch, sample_state) -> None:
    async def fake_parallel(_state, targets):
        assert "constraints" in targets
        return {
            "data_flow_narrative": DataFlowNarrative(narrative="Source to target", steps=["Extract", "Load"]),
            "diagrams": [MermaidDiagram(diagram_type="flowchart", mermaid_source="flowchart TD\nA-->B")],
            "glossary": [GlossaryEntry(term="customer_id", definition="Customer identifier")],
            "constraints": [
                BusinessConstraint(
                    constraint_id="BC-001",
                    business_rule_id="BR-001",
                    description="Only active customers are reported",
                ),
            ],
            "dq_risk_summary": DQRiskSummary(risks=["Null ids"], narrative="Validate DQ"),
            "ownership": PipelineOwnership(domain="Finance", consumers=["BI"]),
        }

    monkeypatch.setattr(node3b_module, "_run_parallel", fake_parallel)

    result = node3b_module.node3b_func_parallel(sample_state)

    assert result.functional_spec_draft.data_flow_narrative.steps == ["Extract", "Load"]
    assert result.functional_spec_draft.diagrams[0].diagram_type == "flowchart"
    assert result.functional_spec_draft.glossary[0].term == "customer_id"
    assert result.functional_spec_draft.constraints[0].business_rule_id == "BR-001"
    assert result.functional_spec_draft.dq_risk_summary.risks == ["Null ids"]
    assert result.functional_spec_draft.ownership.domain == "Finance"


def test_parallel_constraints_complete_missing_business_rules(sample_analysis_package) -> None:
    rules = [rule.model_dump() for rule in sample_analysis_package.business_rules[:2]]

    constraints = node3b_module._complete_constraints_from_rules([], rules)

    assert len(constraints) == 2
    assert {constraint.business_rule_id for constraint in constraints} == {
        rule["rule_id"] for rule in rules
    }


def test_functional_acceptance_criteria_are_derived_from_business_rules(monkeypatch, sample_state) -> None:
    monkeypatch.setattr(
        node3b_module,
        "_run_parallel",
        lambda _state, _targets: node3b_module.asyncio.sleep(
            0,
            result={
                "constraints": node3b_module._complete_constraints_from_rules(
                    [],
                    [rule.model_dump() for rule in sample_state.analysis_package.business_rules[:1]],
                ),
            },
        ),
    )

    result = node3b_module.node3b_func_parallel(sample_state)

    constraint = result.functional_spec_draft.constraints[0]
    assert constraint.business_rule_id == sample_state.analysis_package.business_rules[0].rule_id
    assert constraint.migration_note
