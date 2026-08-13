from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field, model_validator

from app.Agents.orchestrator.config import GateID
from app.Agents.orchestrator.hitl import (
    allowed_feedback_impacts_for_gate,
    rework_instruction_from_log,
)
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    FeedbackImpact,
    GateRecord,
    GateStatus,
    HITLLogEntry,
    MacroReviewPhase,
    MMISGlobalState,
    RunStatus,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ReviewAmendment(BaseModel):
    """A reviewer-requested correction captured at a global HITL gate."""

    artifact_ref: Optional[str] = None
    section: Optional[str] = None
    field_path: Optional[str] = None
    current_value: Optional[Any] = None
    requested_value: Optional[Any] = None
    comment: Optional[str] = None


class GateDecision(BaseModel):
    """Human review decision submitted to a global HITL gate."""

    gate_id: GateID
    decision_type: DecisionType
    reviewer: str
    feedback_impact: Optional[FeedbackImpact] = None
    notes: Optional[str] = None
    amendments: list[ReviewAmendment] = Field(default_factory=list)
    target_agent: Optional[AgentName] = None
    timestamp: str = Field(default_factory=_utc_now)

    @model_validator(mode="after")
    def validate_decision_payload(self) -> GateDecision:
        if (
            self.decision_type in {DecisionType.REWORK, DecisionType.REJECT}
            and self.feedback_impact is None
            and self.target_agent is None
        ):
            raise ValueError(f"{self.decision_type.value} decisions require feedback_impact or target_agent")
        if self.decision_type in {DecisionType.REJECT, DecisionType.ESCALATE} and not self.notes:
            raise ValueError(f"{self.decision_type.value} decisions require notes")
        return self


def create_pending_gate(
    state: MMISGlobalState,
    gate_id: GateID | str,
    created_at: Optional[str] = None,
    review_phase: MacroReviewPhase | str | None = None,
) -> MMISGlobalState:
    """Mark a global gate as pending and pause the run for review."""

    gate = GateID(gate_id)
    existing_gate = state.gates.get(gate.value)
    phase = _review_phase_for_pending_gate(gate, state, review_phase)
    state.gates[gate.value] = GateRecord(
        gate_id=gate.value,
        status=GateStatus.PENDING,
        review_phase=phase,
        created_at=created_at or (
            existing_gate.created_at
            if existing_gate and existing_gate.status == GateStatus.PENDING
            else _utc_now()
        ),
    )
    state.current_review_phase = phase
    state.status = RunStatus.PENDING_REVIEW
    return state


def apply_gate_decision(
    state: MMISGlobalState,
    decision: GateDecision,
) -> MMISGlobalState:
    """Apply a human decision to state and append an immutable HITL log entry."""

    target_agent = decision.target_agent
    if decision.decision_type in {DecisionType.REWORK, DecisionType.REJECT}:
        target_agent = target_agent or resolve_target_agent_from_impact(
            decision.feedback_impact,
        )

    existing_gate = state.gates.get(decision.gate_id.value)
    if existing_gate is None:
        raise ValueError(
            f"Gate '{decision.gate_id.value}' has not been opened for review"
        )
    if existing_gate.status != GateStatus.PENDING:
        raise ValueError(
            f"Gate '{decision.gate_id.value}' is not pending review"
        )
    if (
        decision.feedback_impact is not None
        and decision.feedback_impact
        not in allowed_feedback_impacts_for_gate(
            decision.gate_id,
            existing_gate.review_phase,
        )
    ):
        raise ValueError(
            f"feedback_impact '{decision.feedback_impact.value}' is not valid "
            f"for gate '{decision.gate_id.value}'"
        )

    status = _status_for_decision(decision.decision_type)
    state.gates[decision.gate_id.value] = GateRecord(
        gate_id=decision.gate_id.value,
        status=status,
        reviewer=decision.reviewer,
        decision=decision.decision_type,
        review_phase=existing_gate.review_phase,
        feedback_impact=decision.feedback_impact,
        target_agent=target_agent,
        notes=decision.notes,
        amendments=[item.model_dump() for item in decision.amendments],
        created_at=existing_gate.created_at if existing_gate else None,
        resolved_at=decision.timestamp,
    )
    log_entry = HITLLogEntry(
        gate_id=decision.gate_id.value,
        reviewer=decision.reviewer,
        decision=decision.decision_type,
        review_phase=existing_gate.review_phase,
        feedback_impact=decision.feedback_impact,
        target_agent=target_agent,
        notes=decision.notes,
        amendments=[item.model_dump() for item in decision.amendments],
        timestamp=decision.timestamp,
    )
    state.hitl_log.append(log_entry)

    if decision.decision_type in {DecisionType.REWORK, DecisionType.REJECT}:
        state.rework_instruction = rework_instruction_from_log(log_entry).model_dump(
            mode="json"
        )
    else:
        state.rework_instruction = None

    if decision.decision_type == DecisionType.ESCALATE:
        state.status = RunStatus.BLOCKED

    return state


def resolve_target_agent_from_impact(
    feedback_impact: FeedbackImpact | str | None,
) -> AgentName:
    """Map human-facing feedback impact to the earliest affected agent."""

    if feedback_impact is None:
        raise ValueError("feedback_impact is required to resolve target agent")

    impact = FeedbackImpact(feedback_impact)
    target_by_impact = {
        FeedbackImpact.SOURCE_ANALYSIS: AgentName.AGENT_1,
        FeedbackImpact.DOCUMENTATION: AgentName.AGENT_2,
        FeedbackImpact.FUTURE_STATE: AgentName.AGENT_3,
        FeedbackImpact.ARCHITECTURE: AgentName.AGENT_4,
        FeedbackImpact.IMPLEMENTATION: AgentName.AGENT_5,
    }
    return target_by_impact[impact]


def _status_for_decision(decision_type: DecisionType) -> GateStatus:
    if decision_type == DecisionType.APPROVE:
        return GateStatus.PASSED
    if decision_type in {DecisionType.REWORK, DecisionType.REJECT}:
        return GateStatus.REWORK_REQUESTED
    if decision_type == DecisionType.ESCALATE:
        return GateStatus.BLOCKED
    return GateStatus.FAILED


def _review_phase_for_pending_gate(
    gate: GateID,
    state: MMISGlobalState,
    review_phase: MacroReviewPhase | str | None,
) -> MacroReviewPhase | None:
    if review_phase is not None:
        return MacroReviewPhase(review_phase)
    legacy_phase_by_gate = {
        GateID.MACRO_GATE_3: MacroReviewPhase.FUTURE_STATE,
        GateID.MACRO_GATE_4: MacroReviewPhase.ARCHITECTURE,
        GateID.MACRO_GATE_5: MacroReviewPhase.IMPLEMENTATION,
    }
    if gate in legacy_phase_by_gate:
        return legacy_phase_by_gate[gate]
    if gate == GateID.MACRO_REVIEW_GATEWAY or gate == GateID.AGENT_4_REVIEW:
        return state.current_review_phase
    return None
