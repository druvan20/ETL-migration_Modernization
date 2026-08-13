"""Prepare selective regeneration after HITL rejection."""

from __future__ import annotations

from datetime import UTC, datetime

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.nodes.hitl_review import ALLOWED_AFFECTED_SECTIONS
from app.Agents.architecture_agent.state import Agent4State, ReviewSection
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
)

logger = get_logger(__name__)


def _validate_affected_sections(sections: object) -> list[ReviewSection]:
    if not isinstance(sections, list) or not sections:
        raise ValueError("Rejected HITL review requires affected sections.")

    invalid = [
        section for section in sections if section not in ALLOWED_AFFECTED_SECTIONS
    ]
    if invalid:
        raise ValueError(
            "Invalid affected section(s): "
            f"{', '.join(str(section) for section in invalid)}. "
            f"Allowed: {', '.join(ALLOWED_AFFECTED_SECTIONS)}."
        )
    return sections  # type: ignore[return-value]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _with_rejection_audit(
    state: Agent4State,
    affected_sections: list[ReviewSection],
    blocked: bool = False,
) -> MMISGlobalState | dict | None:
    global_state = state.get("global_state")
    gate_id = state.get("gate_id") or f"agent_4_review::{state['run_id']}"
    timestamp = _now()
    feedback_impact = FeedbackImpact.ARCHITECTURE
    notes = state.get("hitl_comments") or ""
    gate_payload = {
        "gate_id": gate_id,
        "status": GateStatus.BLOCKED.value if blocked else GateStatus.REWORK_REQUESTED.value,
        "reviewer": state.get("hitl_reviewer"),
        "decision": DecisionType.REWORK.value,
        "feedback_impact": feedback_impact.value,
        "target_agent": AgentName.AGENT_4.value,
        "review_phase": MacroReviewPhase.ARCHITECTURE.value,
        "notes": notes,
        "created_at": timestamp,
        "resolved_at": timestamp,
    }
    log_payload = {
        "gate_id": gate_id,
        "reviewer": state.get("hitl_reviewer") or "unknown",
        "decision": DecisionType.REWORK.value,
        "feedback_impact": feedback_impact.value,
        "target_agent": AgentName.AGENT_4.value,
        "review_phase": MacroReviewPhase.ARCHITECTURE.value,
        "notes": notes,
        "timestamp": timestamp,
    }
    error_payload = {
        "error_type": "Agent4ReviewBlocked",
        "message": "Maximum Agent 4 review iterations exceeded.",
        "node_name": "agent_4.prepare_regeneration",
        "recoverable": False,
        "timestamp": timestamp,
        "details": {
            "affected_sections": affected_sections,
            "review_iteration": state.get("review_iteration"),
        },
    }
    if isinstance(global_state, dict):
        updated = dict(global_state)
        gates = dict(updated.get("gates") or {})
        gates[gate_id] = gate_payload
        updated["gates"] = gates
        updated["hitl_log"] = list(updated.get("hitl_log") or []) + [log_payload]
        if blocked:
            updated["errors"] = list(updated.get("errors") or []) + [error_payload]
        return updated
    if isinstance(global_state, MMISGlobalState):
        updated_model = global_state.model_copy(deep=True)
        updated_model.gates[gate_id] = GateRecord(**gate_payload)
        updated_model.hitl_log.append(HITLLogEntry(**log_payload))
        if blocked:
            updated_model.errors.append(ErrorRecord(**error_payload))
        return updated_model
    return global_state


def prepare_regeneration(state: Agent4State) -> Agent4State:
    """Validate rejection payload and update regeneration state."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "prepare_regeneration"}
    with log_context(run_id=run_id, node="prepare_regeneration"):
        logger.info("Starting prepare_regeneration node.", extra=log_extra)
        if state.get("hitl_decision") != "rejected":
            raise ValueError("prepare_regeneration requires hitl_decision='rejected'.")

        comments = (state.get("hitl_comments") or "").strip()
        if not comments:
            raise ValueError("Rejected HITL review requires comments.")

        affected_sections = _validate_affected_sections(
            state.get("hitl_affected_sections")
        )
        review_iteration = int(state.get("review_iteration", 0)) + 1
        max_iterations = int(state.get("max_review_iterations", 3))
        if review_iteration > max_iterations:
            audited_global_state = _with_rejection_audit(
                {**state, "review_iteration": review_iteration},
                affected_sections,
                blocked=True,
            )
            state["global_state"] = audited_global_state
            raise ValueError(
                "Maximum Agent 4 review iterations exceeded: "
                f"{review_iteration}>{max_iterations}."
            )

        section_feedback = dict(state.get("section_feedback", {}))
        for section in affected_sections:
            section_feedback[section] = comments

        review_history = list(state.get("review_history", []))
        review_history.append(
            {
                "iteration": review_iteration,
                "gate_id": state.get("gate_id"),
                "decision": DecisionType.REWORK.value,
                "reviewer": state.get("hitl_reviewer"),
                "comments": comments,
                "affected_sections": affected_sections,
                "draft_plan_path": state.get("draft_plan_path"),
                "draft_review_manifest_path": state.get("draft_review_manifest_path"),
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )

        logger.info(
            "Prepared regeneration for sections: %s.",
            ", ".join(affected_sections),
            extra=log_extra,
        )
        return {
            "sections_to_regenerate": affected_sections,
            "section_feedback": section_feedback,
            "review_iteration": review_iteration,
            "review_history": review_history,
            "global_state": _with_rejection_audit(
                {**state, "review_iteration": review_iteration},
                affected_sections,
            ),
            "hitl_decision": None,
            "hitl_comments": None,
            "hitl_affected_sections": None,
            "hitl_resume_payload": None,
            "critique_decision": None,
            "critique_comments": None,
            "critique_affected_sections": None,
            "critique_rejection_count": 0,
        }
