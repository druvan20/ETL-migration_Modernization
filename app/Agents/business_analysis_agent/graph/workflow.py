"""Execution controller for the Business Analysis & Future-State Agent."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, TypeVar
from uuid import uuid4

from pydantic import BaseModel

from ..artifacts import save_future_state_brief
from ..hitl import save_hitl_request
from ..schemas.inputs import AgentInputBundle
from ..schemas.outputs import (
    FutureStateDesignBrief,
    InputContractOutput,
)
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
from ..settings import BusinessAnalysisAgentSettings
from .state import AgentError, BusinessAnalysisState, TraceEvent, make_initial_state


T = TypeVar("T", bound=BaseModel)


class BusinessAnalysisExecutionError(Exception):
    """Raised when BA execution cannot produce a valid brief."""


def run_business_analysis_agent(
    input_bundle: AgentInputBundle,
    *,
    run_id: str | None = None,
    persist_artifacts: bool = True,
    output_dir: str | Path | None = None,
    settings: BusinessAnalysisAgentSettings | None = None,
    use_langgraph: bool = True,
) -> FutureStateDesignBrief:
    """Run the BA agent and return the final FutureStateDesignBrief."""

    state = run_business_analysis_state(
        input_bundle,
        run_id=run_id,
        persist_artifacts=persist_artifacts,
        output_dir=output_dir,
        settings=settings,
        use_langgraph=use_langgraph,
    )
    if state.get("errors"):
        messages = "; ".join(error.get("message", "unknown error") for error in state["errors"])
        raise BusinessAnalysisExecutionError(messages)
    final_report = state.get("final_report")
    if not isinstance(final_report, FutureStateDesignBrief):
        raise BusinessAnalysisExecutionError("BA execution completed without a FutureStateDesignBrief.")
    return final_report


def run_business_analysis_state(
    input_bundle: AgentInputBundle,
    *,
    run_id: str | None = None,
    persist_artifacts: bool = True,
    output_dir: str | Path | None = None,
    settings: BusinessAnalysisAgentSettings | None = None,
    use_langgraph: bool = True,
) -> BusinessAnalysisState:
    """
    Run the deterministic graph-compatible workflow.

    First-wave workers execute in parallel where possible. Each worker output is
    immediately validated through its Pydantic contract before downstream nodes
    read it.
    """

    resolved_run_id = run_id or f"ba_{uuid4().hex}"
    if use_langgraph:
        from .supervisor import run_business_analysis_langgraph

        return run_business_analysis_langgraph(
            input_bundle,
            run_id=resolved_run_id,
            persist_artifacts=persist_artifacts,
            output_dir=output_dir,
            settings=settings,
        )

    state = make_initial_state(input_bundle=input_bundle, run_id=resolved_run_id)

    try:
        input_contract = _run_node(
            state,
            "input_contract_normalizer",
            normalize_input_contract,
            input_bundle,
            expected_type=InputContractOutput,
        )
        state["input_contract_output"] = input_contract
        if not input_contract.can_continue:
            raise BusinessAnalysisExecutionError("Input contract has blocking validation errors.")

        with ThreadPoolExecutor(max_workers=4) as executor:
            brs_future = executor.submit(
                _run_node,
                state,
                "business_rule_synthesizer",
                synthesize_business_rules,
                input_bundle,
                expected_type=Any,
            )
            wp_future = executor.submit(
                _run_node,
                state,
                "workload_profiler",
                profile_workload,
                input_bundle,
                expected_type=Any,
            )
            pc_future = executor.submit(
                _run_node,
                state,
                "pattern_classifier",
                classify_patterns,
                input_bundle,
                expected_type=Any,
            )
            gov_future = executor.submit(
                _run_node,
                state,
                "governance_reviewer",
                review_governance,
                input_bundle,
                expected_type=Any,
            )

            business_rules = brs_future.result()
            workload_profile = wp_future.result()
            pattern_classification = pc_future.result()
            governance_review = gov_future.result()

        state["business_rules_output"] = business_rules
        state["workload_profile_output"] = workload_profile
        state["pattern_classification_output"] = pattern_classification
        state["governance_review_output"] = governance_review

        target_options = _run_node(
            state,
            "target_option_mapper",
            map_target_options,
            input_bundle,
            workload_profile,
            pattern_classification,
            expected_type=Any,
        )
        state["target_options_output"] = target_options

        sizing_cost = _run_node(
            state,
            "sizing_cost_estimator",
            estimate_sizing_cost,
            workload_profile,
            target_options,
            expected_type=Any,
        )
        state["sizing_cost_output"] = sizing_cost

        risk_register = _run_node(
            state,
            "risk_redesign_register",
            build_risk_redesign_register,
            business_rules,
            workload_profile,
            pattern_classification,
            target_options,
            governance_review,
            sizing_cost,
            expected_type=Any,
        )
        state["risk_redesign_output"] = risk_register

        evaluator = _run_node(
            state,
            "critic_evaluator",
            evaluate_brief_parts,
            target_options,
            risk_register,
            governance_review,
            sizing_cost,
            expected_type=Any,
        )
        state["evaluator_output"] = evaluator

        hitl_gate = _run_node(
            state,
            "conditional_hitl_gate",
            decide_hitl_gate,
            input_contract,
            business_rules,
            governance_review,
            risk_register,
            sizing_cost,
            expected_type=Any,
        )
        state["hitl_gate_output"] = hitl_gate

        final_report = _run_node(
            state,
            "future_state_brief_synthesizer",
            assemble_future_state_brief,
            run_id=state["run_id"],
            bundle=input_bundle,
            input_contract=input_contract,
            business_rules=business_rules,
            workload_profile=workload_profile,
            pattern_classification=pattern_classification,
            target_options=target_options,
            governance_review=governance_review,
            sizing_cost=sizing_cost,
            risk_register=risk_register,
            evaluator=evaluator,
            hitl_gate=hitl_gate,
            expected_type=FutureStateDesignBrief,
        )
        state["final_report"] = final_report
        if persist_artifacts:
            hitl_request_ref = save_hitl_request(final_report, output_dir=output_dir)
            artifact_refs = save_future_state_brief(
                final_report,
                output_dir=output_dir,
                hitl_request_ref=hitl_request_ref,
                retrieved_contexts=state.get("retrieved_contexts"),
                retrieval_diagnostics=state.get("retrieval_diagnostics"),
            )
            state["artifact_refs"] = artifact_refs.model_dump()
    except Exception as exc:
        _append_error(state, "business_analysis_agent", exc, recoverable=False)

    return state


def _run_node(
    state: BusinessAnalysisState,
    node_name: str,
    fn: Callable[..., T],
    *args: Any,
    expected_type: type[T] | Any,
    **kwargs: Any,
) -> T:
    start = perf_counter()
    _append_trace(state, node_name, "start")
    try:
        output = fn(*args, **kwargs)
        if expected_type is not Any:
            output = expected_type.model_validate(output.model_dump() if isinstance(output, BaseModel) else output)
        elif isinstance(output, BaseModel):
            type(output).model_validate(output.model_dump())
        duration_ms = (perf_counter() - start) * 1000
        _append_trace(state, node_name, "end", duration_ms=duration_ms)
        return output
    except Exception as exc:
        duration_ms = (perf_counter() - start) * 1000
        _append_trace(state, node_name, "end", duration_ms=duration_ms, note=str(exc))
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
