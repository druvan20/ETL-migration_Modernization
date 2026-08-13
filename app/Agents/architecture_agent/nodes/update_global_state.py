"""Update MMIS global state after Agent 4 approval."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    ErrorRecord,
    FeedbackImpact,
    GateRecord,
    GateStatus,
    HITLLogEntry,
    MacroReviewPhase,
    MMISGlobalState,
    PipelineRunEvent,
    RunStatus,
)

logger = get_logger(__name__)


FINAL_REF_FIELDS = (
    "adrs_ref",
    "migration_plan_ref",
    "build_spec_ref",
    "architecture_diagram_ref",
    "diagram_ref",
    "final_artifacts_ref",
)


def _copy_global_state(global_state: MMISGlobalState) -> MMISGlobalState:
    return global_state.model_copy(deep=True)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _require_final_refs(state: Agent4State) -> dict[str, str]:
    output_paths = state.get("output_paths") or {}
    missing = [field for field in FINAL_REF_FIELDS if not output_paths.get(field)]
    if missing:
        raise ValueError(
            "Cannot update global state; missing final artifact refs: "
            f"{', '.join(missing)}."
        )
    return {field: str(output_paths[field]) for field in FINAL_REF_FIELDS}


def _review_history(state: Agent4State) -> list[dict[str, Any]]:
    history = list(state.get("review_history", []))
    history.append(
        {
            "iteration": state.get("review_iteration", 0),
            "gate_id": state.get("gate_id"),
            "decision": state.get("hitl_decision"),
            "reviewer": state.get("hitl_reviewer"),
            "comments": state.get("hitl_comments"),
            "affected_sections": state.get("hitl_affected_sections"),
            "timestamp": _now(),
        }
    )
    return history


def _append_failure(global_state: MMISGlobalState, exc: Exception) -> MMISGlobalState:
    failed_state = _copy_global_state(global_state)
    failed_state.status = RunStatus.FAILED
    failed_state.errors.append(
        ErrorRecord(
            error_type=exc.__class__.__name__,
            message=str(exc),
            node_name="agent_4.update_global_state",
            recoverable=False,
            timestamp=_now(),
            details={"agent": AgentName.AGENT_4.value},
        )
    )
    failed_state.pipeline_run_history.append(
        PipelineRunEvent(
            node_name="agent_4.update_global_state",
            status="failed",
            timestamp=_now(),
            trigger="agent_4",
            details={"error_type": exc.__class__.__name__},
        )
    )
    return failed_state


def update_global_state(state: Agent4State) -> Agent4State:
    """Set final approved Agent 4 refs and audit records on MMISGlobalState."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "update_global_state"}
    with log_context(run_id=run_id, node="update_global_state"):
        logger.info("Starting update_global_state node.", extra=log_extra)
        source_global_state = state.get("global_state")
        if isinstance(source_global_state, dict):
            source_global_state = MMISGlobalState.model_validate(source_global_state)
        if not isinstance(source_global_state, MMISGlobalState):
            raise ValueError("Agent 4 state is missing a valid MMISGlobalState.")

        try:
            if state.get("hitl_decision") != "approved":
                raise ValueError(
                    "Global state update requires approved HITL decision."
                )

            final_refs = _require_final_refs(state)
            updated_global_state = _copy_global_state(source_global_state)
            resolved_at = _now()

            for field, value in final_refs.items():
                setattr(updated_global_state, field, value)

            gate_id = state.get("gate_id") or f"agent_4_review::{run_id}"
            existing_gate = updated_global_state.gates.get(gate_id)
            updated_global_state.gates[gate_id] = GateRecord(
                gate_id=gate_id,
                status=GateStatus.PASSED,
                reviewer=state.get("hitl_reviewer"),
                decision=DecisionType.APPROVE,
                feedback_impact=FeedbackImpact.ARCHITECTURE,
                review_phase=MacroReviewPhase.ARCHITECTURE,
                target_agent=AgentName.AGENT_4,
                notes=(
                    state.get("hitl_comments")
                    or f"Review manifest: {state.get('draft_review_manifest_path')}"
                ),
                created_at=existing_gate.created_at if existing_gate else resolved_at,
                resolved_at=resolved_at,
            )
            updated_global_state.hitl_log.append(
                HITLLogEntry(
                    gate_id=gate_id,
                    reviewer=state.get("hitl_reviewer") or "unknown",
                    decision=DecisionType.APPROVE,
                    feedback_impact=FeedbackImpact.ARCHITECTURE,
                    review_phase=MacroReviewPhase.ARCHITECTURE,
                    target_agent=AgentName.AGENT_4,
                    notes=state.get("hitl_comments"),
                    timestamp=resolved_at,
                )
            )
            updated_global_state.pipeline_run_history.append(
                PipelineRunEvent(
                    node_name="agent_4",
                    status="completed",
                    timestamp=resolved_at,
                    trigger="agent_4",
                    details={
                        "review_iteration": state.get("review_iteration", 0),
                        "final_refs": final_refs,
                        "review_history": _review_history(state),
                    },
                )
            )
            updated_global_state.status = RunStatus.GENERATING
            updated_global_state.entry_agent = AgentName.AGENT_5

            logger.info(
                "Completed update_global_state node with final refs set.",
                extra=log_extra,
            )
            return {"global_state": updated_global_state}
        except Exception as exc:
            failed_global_state = _append_failure(source_global_state, exc)
            logger.exception(
                "Failed update_global_state node: %s.",
                exc,
                extra=log_extra,
            )
            return {"global_state": failed_global_state}
