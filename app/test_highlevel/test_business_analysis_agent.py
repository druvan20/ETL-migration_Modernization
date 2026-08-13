from __future__ import annotations

import json
from pathlib import Path

from app.Agents.business_analysis_agent.agent import run as run_agent3
from app.Agents.business_analysis_agent.graph.workflow import (
    run_business_analysis_agent,
    run_business_analysis_state,
)
from app.Agents.business_analysis_agent.kb.rag import LocalRAGIndex
from app.Agents.business_analysis_agent.schemas.inputs import TransformationStep
from app.Agents.business_analysis_agent.schemas.loaders import load_agent_input_bundle
from app.Agents.business_analysis_agent.settings import BusinessAnalysisAgentSettings
from app.Agents.business_analysis_agent.sub_agents.workers import evaluate_brief_parts
from app.Agents.orchestrator.open_questions import (
    answer_open_question,
    refresh_open_questions_for_node,
)
from app.mmis_global_state import MMISGlobalState


APP_ROOT = Path(__file__).resolve().parents[1]
MOCKS = APP_ROOT / "Agents" / "business_analysis_agent" / "mocks"
NO_LLM = BusinessAnalysisAgentSettings(enable_llm=False)


def _bundle(target_config: dict | None = None):
    return load_agent_input_bundle(
        MOCKS / "legacy_analysis_report.json",
        MOCKS / "technical_spec_v3.md",
        MOCKS / "functional_spec_v3.md",
        target_config=target_config,
    )


def _run_brief(target_config: dict | None = None, run_id: str = "test_run"):
    return run_business_analysis_agent(
        _bundle(target_config),
        run_id=run_id,
        persist_artifacts=False,
        settings=NO_LLM,
    )


def test_valid_upstream_specs_produce_ranked_future_state_brief():
    brief = _run_brief({"target_platform": "gcp", "backfill_horizon_months": 24}, "test_run_valid")

    assert brief.provenance.source_pipeline_id == _bundle().legacy_analysis_report.pipeline_id
    assert brief.target_options_ranked.selected_option_rank is None
    assert len(brief.target_options_ranked.options) >= 3
    assert brief.target_options_ranked.options[0].option_name.startswith("GCP")
    assert brief.recommended_architecture_inputs.ranked_target_option_names


def test_upstream_operation_aliases_and_missing_segments_are_normalized():
    bundle = _bundle({"target_platform": "gcp"})
    raw_step = bundle.legacy_analysis_report.transformation_steps[0].model_dump(
        mode="json"
    )
    raw_step["operation_type"] = "aggregation"
    raw_step["segment_id"] = None
    normalized_step = TransformationStep.model_validate(raw_step)

    assert normalized_step.segment_id == "segment_unknown"
    assert normalized_step.operation_type.value == "aggregate"


def test_pii_triggers_governance_risk_and_conditional_hitl():
    bundle = _bundle({"target_platform": "gcp"})
    first_entry = bundle.legacy_analysis_report.schema_inventory[0]
    pii_entry = first_entry.model_copy(update={"pii_columns": ["email_address"]})
    report = bundle.legacy_analysis_report.model_copy(
        update={
            "schema_inventory": [
                pii_entry,
                *bundle.legacy_analysis_report.schema_inventory[1:],
            ]
        }
    )
    pii_bundle = bundle.model_copy(update={"legacy_analysis_report": report})
    brief = run_business_analysis_agent(
        pii_bundle,
        run_id="test_run_pii",
        persist_artifacts=False,
        settings=NO_LLM,
    )

    assert any(finding.finding_id == "GOV-001" for finding in brief.governance_review.findings)
    assert any("Privacy Office" == role for role in brief.hitl_gate.reviewer_roles)
    assert any(risk.category == "compliance" for risk in brief.risk_redesign_register.risks)


def test_volume_profile_generates_sizing_assumptions_and_cost_caveats():
    brief = _run_brief({"target_platform": "gcp"}, "test_run_sizing")

    assert brief.sizing_cost_assumptions.assumptions
    assert brief.sizing_cost_assumptions.cost_caveats
    assert brief.sizing_cost_assumptions.requires_finops_review is True
    if brief.workload_profile.peak_daily_rows == 0:
        assert any(assumption.value == "unknown" for assumption in brief.sizing_cost_assumptions.assumptions)
        assert any(signal.blocking_decision_required for signal in brief.workload_profile.scalability_constraints)


def test_missing_target_config_keeps_ranked_alternatives_instead_of_final_stack():
    brief = _run_brief(run_id="test_run_missing_config")

    assert brief.input_contract.target_config_present is False
    assert brief.target_options_ranked.selected_option_rank is None
    assert len(brief.target_options_ranked.options) == 3
    assert any("Missing target_config" in reason for reason in brief.hitl_gate.reasons)


def test_input_contract_blocks_unsupported_schema_version():
    bundle = _bundle({"target_platform": "gcp"})
    bad_report = bundle.legacy_analysis_report.model_copy(update={"schema_version": "9.0.0"})
    bad_bundle = bundle.model_copy(update={"legacy_analysis_report": bad_report})

    state = run_business_analysis_state(
        bad_bundle,
        run_id="test_run_bad_schema",
        persist_artifacts=False,
        settings=NO_LLM,
    )

    assert state["errors"]
    assert state["final_report"] is None


def test_evaluator_catches_hallucinated_target_service():
    brief = _run_brief({"target_platform": "gcp"}, "test_run_eval")
    bad_option = brief.target_options_ranked.options[0].model_copy(
        update={"services": ["Imaginary Cloud Warehouse"]}
    )
    bad_options = brief.target_options_ranked.model_copy(update={"options": [bad_option]})

    evaluator = evaluate_brief_parts(
        bad_options,
        brief.risk_redesign_register,
        brief.governance_review,
        brief.sizing_cost_assumptions,
    )

    assert evaluator.passed is False
    assert any(finding.check_name == "hallucinated_target_services" for finding in evaluator.findings)


def test_evaluator_catches_missing_evidence_refs():
    brief = _run_brief({"target_platform": "gcp"}, "test_run_evidence")
    bad_option = brief.target_options_ranked.options[0].model_copy(update={"evidence_refs": []})
    bad_options = brief.target_options_ranked.model_copy(update={"options": [bad_option]})

    evaluator = evaluate_brief_parts(
        bad_options,
        brief.risk_redesign_register,
        brief.governance_review,
        brief.sizing_cost_assumptions,
    )

    assert evaluator.passed is False
    assert any(finding.check_name == "evidence_coverage" for finding in evaluator.findings)


def test_workflow_persists_json_and_markdown_artifacts(tmp_path):
    state = run_business_analysis_state(
        _bundle({"target_platform": "gcp"}),
        run_id="test_run_artifacts",
        persist_artifacts=True,
        output_dir=tmp_path,
        settings=NO_LLM,
    )

    refs = state["artifact_refs"]
    assert refs is not None
    json_path = Path(refs["json_ref"])
    markdown_path = Path(refs["markdown_ref"])
    handoff_path = Path(refs["architecture_handoff_ref"])
    rag_contexts_path = Path(refs["rag_contexts_ref"])
    assert json_path.exists()
    assert markdown_path.exists()
    assert handoff_path.exists()
    assert rag_contexts_path.exists()
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "Future-State Design Brief" in markdown
    assert "## RAG Context Used" in markdown
    assert "## Critic Acceptance Criteria" in markdown
    assert "Retrieval diagnostics" in markdown
    assert "future_state_brief_json_ref" in handoff_path.read_text(encoding="utf-8")


def test_orchestrator_adapter_writes_workspace_future_state_ref(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("BA_AGENT_ENABLE_LLM", "false")
    workspace = tmp_path / "agent3_adapter_test"
    state = MMISGlobalState(
        run_id="agent3_adapter_test",
        workspace_path=str(workspace),
        analysis_report_ref=str(MOCKS / "legacy_analysis_report.json"),
        technical_spec_ref=str(MOCKS / "technical_spec_v3.md"),
        functional_spec_ref=str(MOCKS / "functional_spec_v3.md"),
        target_config={"target_platform": "gcp"},
    )

    updated = run_agent3(state)

    assert state.future_state_brief_ref is None
    assert updated.future_state_brief_ref is not None
    assert updated.future_state_brief_ref.startswith(
        str(
            workspace
            / "output"
            / "docs"
            / "business_analysis_agent"
            / "artifacts"
            / "agent3_adapter_test"
            / "v1"
        )
    )
    assert Path(updated.future_state_brief_ref).exists()


def test_agent3_adapter_refreshes_open_questions_and_preserves_answers(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("BA_AGENT_ENABLE_LLM", "false")
    workspace = tmp_path / "agent3_questions_test"
    state = MMISGlobalState(
        run_id="agent3_questions_test",
        workspace_path=str(workspace),
        analysis_report_ref=str(MOCKS / "legacy_analysis_report.json"),
        technical_spec_ref=str(MOCKS / "technical_spec_v3.md"),
        functional_spec_ref=str(MOCKS / "functional_spec_v3.md"),
        target_config={"target_platform": "gcp"},
    )

    updated = run_agent3(state)
    artifact_path = Path(updated.future_state_brief_ref)
    payload = json.loads(artifact_path.read_text(encoding="utf-8"))
    payload["open_questions_for_sme"] = [
        "Confirm the preferred future-state target platform."
    ]
    artifact_path.write_text(json.dumps(payload), encoding="utf-8")
    refresh_open_questions_for_node(updated, "agent_3")

    assert updated.open_questions
    question = updated.open_questions[0]
    assert question.source_agent.value == "agent_3"
    assert question.review_phase.value == "FUTURE_STATE"
    assert question.artifact_ref == updated.future_state_brief_ref

    answered = answer_open_question(
        updated,
        question_id=question.question_id,
        reviewer="drgn",
        answer="SME confirmed the assumption.",
    )
    assert answered.status.value == "ANSWERED"

    refreshed = updated.model_copy(deep=True)
    refresh_open_questions_for_node(refreshed, "agent_3")
    preserved = next(
        item
        for item in refreshed.open_questions
        if item.question_id == question.question_id
    )
    assert preserved.answer == "SME confirmed the assumption."


def test_open_questions_cover_distinct_ambiguities_without_hard_cap(tmp_path):
    artifact = tmp_path / "future_state_brief.json"
    artifact.write_text(
        json.dumps(
            {
                "hitl_gate": {"reviewer_roles": ["Business SME"]},
                "open_questions_for_sme": [
                    "Confirm the target platform.",
                    "Confirm the backfill retention period.",
                    "Confirm the cutover tolerance window.",
                    "Confirm the data residency requirement.",
                    "Confirm the compliance reviewer role.",
                    "Confirm the reporting freshness SLA.",
                ],
                "business_rules": {
                    "rules": [
                        {
                            "rule_id": "BR-001",
                            "open_questions": [
                                "Confirm contact field CD02O_CONTACT8 length.",
                            ],
                            "evidence_refs": ["functional_spec.md#BR-001"],
                            "blocking_decision_required": True,
                        },
                        {
                            "rule_id": "BR-002",
                            "open_questions": [
                                "Confirm contact field CD02O_CONTACT9 length.",
                            ],
                            "evidence_refs": ["functional_spec.md#BR-002"],
                            "blocking_decision_required": True,
                        },
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    state = MMISGlobalState(
        run_id="question_coverage_test",
        future_state_brief_ref=str(artifact),
    )

    refresh_open_questions_for_node(state, "agent_3")

    assert len(state.open_questions) >= 5
    sections = [question.section for question in state.open_questions]
    assert len(sections) == len(set(sections))
    assert all(
        section.startswith("agent_3.future_state_questions.")
        for section in sections
    )
    assert any(
        question.question == "Confirm the reporting freshness SLA."
        for question in state.open_questions
    )
    contact_questions = [
        question
        for question in state.open_questions
        if question.section == "agent_3.future_state_questions.field_contracts"
    ]
    assert len(contact_questions) == 1
    assert "field contracts and length constraints" in contact_questions[0].question
    assert contact_questions[0].evidence_refs == [
        "functional_spec.md#BR-001",
        "functional_spec.md#BR-002",
    ]

def test_open_questions_are_derived_from_blocking_sizing_assumptions(tmp_path):
    artifact = tmp_path / "future_state_brief.json"
    artifact.write_text(
        json.dumps(
            {
                "hitl_gate": {"reviewer_roles": ["FinOps"]},
                "open_questions_for_sme": [],
                "business_rules": {"rules": []},
                "sizing_cost_assumptions": {
                    "assumptions": [
                        {
                            "assumption_id": "SIZE-001",
                            "title": "Peak-day sizing basis",
                            "value": "unknown",
                            "rationale": "Upstream row-count estimates are missing.",
                            "evidence_refs": ["legacy_analysis_report.schema_inventory"],
                            "blocking_decision_required": True,
                        },
                        {
                            "assumption_id": "SIZE-002",
                            "title": "SLA throughput pressure",
                            "value": "unknown",
                            "rationale": "SLA and runtime metrics are missing.",
                            "evidence_refs": ["execution_metadata"],
                            "blocking_decision_required": True,
                        },
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    state = MMISGlobalState(
        run_id="sizing_question_test",
        future_state_brief_ref=str(artifact),
    )

    refresh_open_questions_for_node(state, "agent_3")

    assert len(state.open_questions) == 1
    assert state.open_questions[0].question == (
        "Confirm the volume, SLA, and sizing assumptions for affected source jobs: "
        "legacy_analysis_report.schema_inventory, execution_metadata."
    )
    assert state.open_questions[0].blocking
    assert state.open_questions[0].reviewer_roles == ["FinOps"]

def test_langgraph_nodes_and_rag_contexts_are_recorded():
    state = run_business_analysis_state(
        _bundle({"target_platform": "gcp"}),
        run_id="test_run_graph_trace",
        persist_artifacts=False,
        settings=NO_LLM,
    )

    node_names = {event["node"] for event in state["trace"]}
    assert "planner" in node_names
    assert "target_option_mapper" in node_names
    assert "critic_evaluator" in node_names
    assert "guardrail_schema_validator" in node_names
    assert state["retrieved_contexts"]["target_option_mapper"]
    assert state["retrieved_contexts"]["pattern_classifier"]
    assert state["retrieval_diagnostics"]["target_option_mapper"]["returned"] > 0


def test_rag_uses_category_priority_fallback_for_sparse_query():
    index = LocalRAGIndex()

    result = index.retrieve_with_diagnostics(
        "zzzz_unmatched_query",
        categories={"service_capability"},
        top_k=2,
        min_score=0.99,
    )

    assert result.diagnostics.fallback_used is True
    assert len(result.contexts) == 2
    assert all(context.category == "service_capability" for context in result.contexts)
    assert all(context.retrieval_reason == "category_priority_fallback" for context in result.contexts)


def test_rag_retrieves_richer_gcp_service_capability_matrix():
    index = LocalRAGIndex()

    result = index.retrieve_with_diagnostics(
        "gcp pii masking lineage dataplex sensitive data protection kms secret manager vpc service controls",
        categories={"service_capability"},
        top_k=4,
    )

    doc_ids = {context.doc_id for context in result.contexts}
    assert "svc_gcp_governance_security" in doc_ids
    assert any("Sensitive Data Protection" in context.body for context in result.contexts)
    assert result.diagnostics.returned >= 1


def test_gcp_target_option_surfaces_supporting_services_for_architecture_handoff():
    brief = _run_brief({"target_platform": "gcp"}, "test_run_richer_gcp_services")

    gcp_option = brief.target_options_ranked.options[0]
    assert gcp_option.platform_family == "gcp"
    assert {
        "Dataflow",
        "Dataform",
        "Dataplex",
        "Sensitive Data Protection",
        "Cloud Monitoring",
        "Cloud Logging",
        "Secret Manager",
        "Cloud KMS",
        "VPC Service Controls",
    } <= set(gcp_option.services)
    assert any("Architecture Agent" in constraint for constraint in gcp_option.constraints)

def test_critic_acceptance_criteria_are_explicit():
    brief = _run_brief({"target_platform": "gcp"}, "test_run_acceptance_criteria")

    criteria = {criterion.criterion_id: criterion for criterion in brief.evaluator.acceptance_criteria}
    assert {"AC-001", "AC-002", "AC-003", "AC-004", "AC-005"} <= set(criteria)
    assert criteria["AC-001"].name == "Evidence coverage"
    assert criteria["AC-002"].name == "Approved target services"
    assert any(finding.check_name == "architecture_boundary" for finding in brief.evaluator.findings)
