"""LangGraph supervisor for the Business Analysis & Future-State Agent."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from ..artifacts import save_future_state_brief
from ..context import MigrationScratchpad
from ..hitl import save_hitl_request
from ..schemas.enums import ConfidenceLevel
from ..schemas.outputs import (
    BusinessRuleSynthesisOutput,
    EvaluatorOutput,
    FutureStateDesignBrief,
    GovernanceReviewOutput,
    InputContractOutput,
    PatternClassificationOutput,
    RecommendationSignal,
    RiskRedesignRegisterOutput,
    SizingCostEstimateOutput,
    TargetOptionsRankedOutput,
    WorkloadProfileOutput,
)
from ..settings import BusinessAnalysisAgentSettings
from ..sub_agents.llm_agents import LLMRefinementError, LLMTokenLimitRefinementError
from ..sub_agents.workers import (
    assemble_future_state_brief,
    build_risk_redesign_register,
    classify_patterns,
    decide_hitl_gate,
    estimate_sizing_cost,
    evaluate_brief_parts,
    map_target_options,
    normalize_input_contract,
    profile_workload,
    review_governance,
    synthesize_business_rules,
)
from .runtime import BusinessAnalysisRuntime, make_runtime
from .state import AgentError, BusinessAnalysisState, TraceEvent, make_initial_state


def build_business_analysis_graph(runtime: BusinessAnalysisRuntime):
    """Compile the production BA supervisor graph."""

    graph = StateGraph(BusinessAnalysisState)
    graph.add_node("input_contract_normalizer", lambda state: _input_contract_node(state))
    graph.add_node("planner", lambda state: _planner_node(state, runtime))
    graph.add_node("business_rule_synthesizer", lambda state: _business_rules_node(state, runtime))
    graph.add_node("workload_profiler", lambda state: _workload_node(state, runtime))
    graph.add_node("pattern_classifier", lambda state: _pattern_node(state, runtime))
    graph.add_node("governance_reviewer", lambda state: _governance_node(state, runtime))
    graph.add_node("target_option_mapper", lambda state: _target_options_node(state, runtime))
    graph.add_node("sizing_cost_estimator", lambda state: _sizing_node(state, runtime))
    graph.add_node("risk_redesign_register", lambda state: _risk_node(state))
    graph.add_node("critic_evaluator", lambda state: _critic_node(state))
    graph.add_node("conditional_hitl_gate", lambda state: _hitl_node(state))
    graph.add_node("brief_synthesizer", lambda state: _synthesizer_node(state))
    graph.add_node("guardrail_schema_validator", lambda state: _guardrail_node(state))
    graph.add_node("artifact_publisher", lambda state: _artifact_node(state, runtime))

    graph.add_edge(START, "input_contract_normalizer")
    graph.add_conditional_edges(
        "input_contract_normalizer",
        _input_contract_route,
        {"continue": "planner", "halt": END},
    )
    graph.add_edge("planner", "business_rule_synthesizer")
    graph.add_edge("planner", "workload_profiler")
    graph.add_edge("planner", "pattern_classifier")
    graph.add_edge("planner", "governance_reviewer")
    graph.add_edge(["workload_profiler", "pattern_classifier"], "target_option_mapper")
    graph.add_edge("target_option_mapper", "sizing_cost_estimator")
    graph.add_edge(
        ["business_rule_synthesizer", "pattern_classifier", "governance_reviewer", "sizing_cost_estimator"],
        "risk_redesign_register",
    )
    graph.add_edge("risk_redesign_register", "critic_evaluator")
    graph.add_conditional_edges(
        "critic_evaluator",
        lambda state: _critic_route(state, runtime.settings),
        {"revise": "planner", "pass": "conditional_hitl_gate"},
    )
    graph.add_edge("conditional_hitl_gate", "brief_synthesizer")
    graph.add_edge("brief_synthesizer", "guardrail_schema_validator")
    graph.add_edge("guardrail_schema_validator", "artifact_publisher")
    graph.add_edge("artifact_publisher", END)
    return graph.compile()


def run_business_analysis_langgraph(
    input_bundle,
    *,
    run_id: str,
    persist_artifacts: bool = True,
    output_dir: str | Path | None = None,
    settings: BusinessAnalysisAgentSettings | None = None,
) -> BusinessAnalysisState:
    """Run the production LangGraph supervisor."""

    runtime = make_runtime(settings)
    if output_dir is not None:
        runtime.settings.output_dir = Path(output_dir)
    runtime.settings.persist_artifacts = persist_artifacts
    state = make_initial_state(input_bundle=input_bundle, run_id=run_id)
    graph = build_business_analysis_graph(runtime)
    return graph.invoke(state)


def _input_contract_node(state: BusinessAnalysisState) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        output = normalize_input_contract(state["input_bundle"])
        result: dict[str, Any] = {"input_contract_output": output}
        if not output.can_continue:
            result["errors"] = [
                AgentError(
                    node="input_contract_normalizer",
                    timestamp_utc=datetime.now(UTC).isoformat(),
                    error_type="InputContractError",
                    message="; ".join(issue.message for issue in output.issues if issue.blocking),
                    recoverable=False,
                )
            ]
        return result

    return _node("input_contract_normalizer", state, work)


def _planner_node(state: BusinessAnalysisState, runtime: BusinessAnalysisRuntime) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        report = state["input_bundle"].legacy_analysis_report
        scratchpad = MigrationScratchpad(
            run_id=state["run_id"],
            pipeline_id=report.pipeline_id,
            source_report_id=report.report_id,
            plan_steps=[
                "Normalize input contract and shared migration context.",
                "Run business rules, workload, pattern, and governance workers.",
                "Use RAG for pattern and target option mapping.",
                "Estimate sizing and aggregate risk/redesign register.",
                "Critic-evaluate, trigger HITL if required, and publish artifacts.",
            ],
            revision_count=state.get("graph_revision_count", 0),
        )
        query = f"{report.pipeline_id} {' '.join(step.description for step in report.transformation_steps)}"
        retrieval = runtime.retrieve_with_diagnostics("planner", query)
        contexts = retrieval.contexts
        scratchpad.rag_contexts["planner"] = contexts
        scratchpad.add_note(
            "planner",
            f"Prepared BA execution plan. LLM enabled={runtime.llm_agent.enabled}.",
            ["legacy_analysis_report"],
        )
        return {
            "scratchpad": scratchpad,
            **_rag_update("planner", retrieval),
        }

    return _node("planner", state, work)


def _business_rules_node(state: BusinessAnalysisState, runtime: BusinessAnalysisRuntime) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        draft = synthesize_business_rules(state["input_bundle"])
        retrieval = runtime.retrieve_with_diagnostics("business_rule_synthesizer", "business rules SME questions data quality compliance")
        contexts = retrieval.contexts
        output = runtime.llm_agent.refine(
            node_name="Business Rule Synthesizer",
            output_model=BusinessRuleSynthesisOutput,
            draft=draft,
            input_bundle=state["input_bundle"],
            rag_contexts=contexts,
            instruction="Reconcile business rules, SME questions, stakeholder ownership, confidence, and blockers.",
        )
        return {
            "business_rules_output": output,
            **_rag_update("business_rule_synthesizer", retrieval),
        }

    return _node("business_rule_synthesizer", state, work)


def _workload_node(state: BusinessAnalysisState, runtime: BusinessAnalysisRuntime) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        draft = profile_workload(state["input_bundle"])
        retrieval = runtime.retrieve_with_diagnostics("workload_profiler", "volume sla frequency concurrency peak backfill sizing")
        contexts = retrieval.contexts
        output = runtime.llm_agent.refine(
            node_name="Workload Profiler",
            output_model=WorkloadProfileOutput,
            draft=draft,
            input_bundle=state["input_bundle"],
            rag_contexts=contexts,
            instruction="Validate workload profile, scale constraints, and sizing inputs without inventing missing numbers.",
        )
        return {
            "workload_profile_output": output,
            **_rag_update("workload_profiler", retrieval),
        }

    return _node("workload_profiler", state, work)


def _pattern_node(state: BusinessAnalysisState, runtime: BusinessAnalysisRuntime) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        draft = classify_patterns(state["input_bundle"])
        query = " ".join(
            pattern
            for step in state["input_bundle"].legacy_analysis_report.transformation_steps
            for pattern in [item.pattern.value if hasattr(item.pattern, "value") else str(item.pattern) for item in step.anti_patterns_detected]
        )
        retrieval = runtime.retrieve_with_diagnostics("pattern_classifier", query or "legacy migration anti patterns archetypes")
        contexts = retrieval.contexts
        try:
            output = runtime.llm_agent.refine(
                node_name="Pattern Classifier",
                output_model=PatternClassificationOutput,
                draft=draft,
                input_bundle=state["input_bundle"],
                rag_contexts=contexts,
                instruction="Classify anti-patterns and archetypes, map them to future-state primitives, and flag redesign blockers.",
            )
        except LLMTokenLimitRefinementError as exc:
            _append_trace(state, "pattern_classifier_llm_refinement", "skip", note=str(exc))
            output = _pattern_output_with_llm_fallback_warning(draft, exc)
        return {
            "pattern_classification_output": output,
            **_rag_update("pattern_classifier", retrieval),
        }

    return _node("pattern_classifier", state, work)



def _pattern_output_with_llm_fallback_warning(
    draft: PatternClassificationOutput,
    exc: Exception,
) -> PatternClassificationOutput:
    evidence_refs = list(
        dict.fromkeys(
            ref
            for item in draft.classifications
            for ref in item.evidence_refs
            if ref
        )
    )[:20]
    fallback_title = "Confirm deterministic Pattern Classifier output after LLM token-limit fallback"
    recommendations = [
        item for item in draft.recommendations if item.title != fallback_title
    ]
    recommendations.append(
        RecommendationSignal(
            title=fallback_title,
            recommendation=(
                "Pattern Classifier LLM summary refinement exceeded the model output limit, "
                "so Agent 3 preserved deterministic per-step classifications. Review the "
                "anti-pattern groups, high-effort redesign candidates, and target primitives "
                "before approving future-state output."
            ),
            evidence_refs=evidence_refs,
            confidence=ConfidenceLevel.MEDIUM,
            assumptions=[str(exc)[:500]],
            blocking_decision_required=True,
        )
    )
    return draft.model_copy(update={"recommendations": recommendations})

def _governance_node(state: BusinessAnalysisState, runtime: BusinessAnalysisRuntime) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        draft = review_governance(state["input_bundle"])
        retrieval = runtime.retrieve_with_diagnostics("governance_reviewer", "pii gdpr ccpa lineage audit data quality")
        contexts = retrieval.contexts
        output = runtime.llm_agent.refine(
            node_name="Governance Data Quality Reviewer",
            output_model=GovernanceReviewOutput,
            draft=draft,
            input_bundle=state["input_bundle"],
            rag_contexts=contexts,
            instruction="Review compliance, data quality, security, audit, and lineage findings.",
        )
        return {
            "governance_review_output": output,
            **_rag_update("governance_reviewer", retrieval),
        }

    return _node("governance_reviewer", state, work)


def _target_options_node(state: BusinessAnalysisState, runtime: BusinessAnalysisRuntime) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        draft = map_target_options(
            state["input_bundle"],
            state["workload_profile_output"],
            state["pattern_classification_output"],
        )
        retrieval = runtime.retrieve_with_diagnostics(
            "target_option_mapper",
            (
                "gcp dataproc bigquery cloud storage composer dataflow pubsub dataform "
                "dataplex knowledge catalog data catalog sensitive data protection secret "
                "manager cloud kms vpc service controls monitoring logging cloud build "
                "artifact registry databricks delta snowflake snowpark"
            ),
        )
        contexts = retrieval.contexts
        output = runtime.llm_agent.refine(
            node_name="Target Stack Mapper",
            output_model=TargetOptionsRankedOutput,
            draft=draft,
            input_bundle=state["input_bundle"],
            rag_contexts=contexts,
            instruction="Use service-catalog RAG to rank future-state target options. Do not choose final deployable architecture.",
        )
        return {
            "target_options_output": output,
            **_rag_update("target_option_mapper", retrieval),
        }

    return _node("target_option_mapper", state, work)


def _sizing_node(state: BusinessAnalysisState, runtime: BusinessAnalysisRuntime) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        draft = estimate_sizing_cost(state["workload_profile_output"], state["target_options_output"])
        retrieval = runtime.retrieve_with_diagnostics("sizing_cost_estimator", "peak rows sla cost finops backfill cluster sizing slots")
        contexts = retrieval.contexts
        output = runtime.llm_agent.refine(
            node_name="Sizing Cost Estimator",
            output_model=SizingCostEstimateOutput,
            draft=draft,
            input_bundle=state["input_bundle"],
            rag_contexts=contexts,
            instruction="Refine sizing assumptions, cost caveats, and FinOps blockers using RAG and deterministic tool outputs.",
        )
        return {
            "sizing_cost_output": output,
            **_rag_update("sizing_cost_estimator", retrieval),
        }

    return _node("sizing_cost_estimator", state, work)


def _risk_node(state: BusinessAnalysisState) -> dict[str, Any]:
    return _node(
        "risk_redesign_register",
        state,
        lambda: {
            "risk_redesign_output": build_risk_redesign_register(
                state["business_rules_output"],
                state["workload_profile_output"],
                state["pattern_classification_output"],
                state["target_options_output"],
                state["governance_review_output"],
                state["sizing_cost_output"],
            )
        },
    )


def _critic_node(state: BusinessAnalysisState) -> dict[str, Any]:
    return _node(
        "critic_evaluator",
        state,
        lambda: {
            "evaluator_output": evaluate_brief_parts(
                state["target_options_output"],
                state["risk_redesign_output"],
                state["governance_review_output"],
                state["sizing_cost_output"],
            )
        },
    )


def _hitl_node(state: BusinessAnalysisState) -> dict[str, Any]:
    return _node(
        "conditional_hitl_gate",
        state,
        lambda: {
            "hitl_gate_output": decide_hitl_gate(
                state["input_contract_output"],
                state["business_rules_output"],
                state["governance_review_output"],
                state["risk_redesign_output"],
                state["sizing_cost_output"],
            )
        },
    )


def _synthesizer_node(state: BusinessAnalysisState) -> dict[str, Any]:
    return _node(
        "brief_synthesizer",
        state,
        lambda: {
            "final_report": assemble_future_state_brief(
                run_id=state["run_id"],
                bundle=state["input_bundle"],
                input_contract=state["input_contract_output"],
                business_rules=state["business_rules_output"],
                workload_profile=state["workload_profile_output"],
                pattern_classification=state["pattern_classification_output"],
                target_options=state["target_options_output"],
                governance_review=state["governance_review_output"],
                sizing_cost=state["sizing_cost_output"],
                risk_register=state["risk_redesign_output"],
                evaluator=state["evaluator_output"],
                hitl_gate=state["hitl_gate_output"],
            )
        },
    )


def _guardrail_node(state: BusinessAnalysisState) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        FutureStateDesignBrief.model_validate(state["final_report"].model_dump())
        return {}

    return _node("guardrail_schema_validator", state, work)


def _artifact_node(state: BusinessAnalysisState, runtime: BusinessAnalysisRuntime) -> dict[str, Any]:
    def work() -> dict[str, Any]:
        if not runtime.settings.persist_artifacts:
            return {}
        brief = state["final_report"]
        output_dir = runtime.settings.output_dir
        hitl_request_ref = save_hitl_request(brief, output_dir=output_dir)
        refs = save_future_state_brief(
            brief,
            output_dir=output_dir,
            hitl_request_ref=hitl_request_ref,
            retrieved_contexts=state.get("retrieved_contexts"),
            retrieval_diagnostics=state.get("retrieval_diagnostics"),
        )
        return {"artifact_refs": refs.model_dump()}

    return _node("artifact_publisher", state, work)


def _input_contract_route(state: BusinessAnalysisState) -> str:
    output = state.get("input_contract_output")
    return "continue" if output and output.can_continue else "halt"


def _critic_route(state: BusinessAnalysisState, settings: BusinessAnalysisAgentSettings) -> str:
    evaluator = state.get("evaluator_output")
    revision_count = state.get("graph_revision_count", 0)
    # Revision is reserved for error-level acceptance failures such as missing
    # evidence or hallucinated services. Warning-level failures are surfaced via
    # HITL so business/compliance owners can decide instead of causing loops.
    if evaluator and not evaluator.passed and revision_count < settings.max_revisions:
        state["graph_revision_count"] = revision_count + 1
        return "revise"
    return "pass"


def _rag_update(node_name: str, retrieval) -> dict[str, Any]:
    return {
        "retrieved_contexts": {node_name: [ctx.model_dump() for ctx in retrieval.contexts]},
        "retrieval_diagnostics": {node_name: retrieval.diagnostics.model_dump()},
    }


def _node(node_name: str, state: BusinessAnalysisState, fn) -> dict[str, Any]:
    start = perf_counter()
    _append_trace(state, node_name, "start")
    try:
        result = fn()
        for value in result.values():
            if isinstance(value, BaseModel):
                type(value).model_validate(value.model_dump())
        _append_trace(state, node_name, "end", duration_ms=(perf_counter() - start) * 1000)
        return result
    except LLMRefinementError as exc:
        _append_trace(state, node_name, "end", duration_ms=(perf_counter() - start) * 1000, note=str(exc))
        _append_error(state, node_name, exc, recoverable=True)
        raise
    except Exception as exc:
        _append_trace(state, node_name, "end", duration_ms=(perf_counter() - start) * 1000, note=str(exc))
        _append_error(state, node_name, exc, recoverable=False)
        raise


def _append_trace(
    state: BusinessAnalysisState,
    node: str,
    phase: str,
    *,
    duration_ms: float | None = None,
    note: str | None = None,
) -> None:
    event: TraceEvent = {
        "node": node,
        "phase": phase,
        "timestamp_utc": datetime.now(UTC).isoformat(),
    }
    if duration_ms is not None:
        event["duration_ms"] = round(duration_ms, 2)
    if note:
        event["note"] = note
    state.setdefault("trace", []).append(event)


def _append_error(
    state: BusinessAnalysisState,
    node: str,
    exc: Exception,
    *,
    recoverable: bool,
) -> None:
    error: AgentError = {
        "node": node,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "error_type": type(exc).__name__,
        "message": str(exc),
        "recoverable": recoverable,
    }
    state.setdefault("errors", []).append(error)
