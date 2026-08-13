from __future__ import annotations

import pytest

from app.Agents.orchestrator.config import GateID
from app.Agents.orchestrator.gates import GateDecision, apply_gate_decision, create_pending_gate
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    FeedbackImpact,
    GateStatus,
    MacroReviewPhase,
    RunStatus,
)
from tests.fixtures.global_state_factory import build_global_state


def test_create_pending_gate_pauses_run_for_review() -> None:
    state = build_global_state()

    result = create_pending_gate(state, GateID.HUMAN_GATEWAY, created_at="2026-01-01T00:00:00Z")

    gate = result.gates[GateID.HUMAN_GATEWAY.value]
    assert result is state
    assert result.status == RunStatus.PENDING_REVIEW
    assert gate.status == GateStatus.PENDING
    assert gate.created_at == "2026-01-01T00:00:00Z"
    assert result.current_review_phase is None


def test_apply_approval_records_passed_gate_and_hitl_log() -> None:
    state = create_pending_gate(build_global_state(), GateID.HUMAN_GATEWAY)
    decision = GateDecision(
        gate_id=GateID.HUMAN_GATEWAY,
        decision_type=DecisionType.APPROVE,
        reviewer="reviewer@example.com",
        notes="Looks good",
    )

    result = apply_gate_decision(state, decision)

    gate = result.gates[GateID.HUMAN_GATEWAY.value]
    assert gate.status == GateStatus.PASSED
    assert gate.decision == DecisionType.APPROVE
    assert gate.reviewer == "reviewer@example.com"
    assert gate.resolved_at == decision.timestamp
    assert result.hitl_log[-1].decision == DecisionType.APPROVE
    assert result.rework_instruction is None


@pytest.mark.parametrize("decision_type", [DecisionType.REWORK, DecisionType.REJECT])
def test_rework_and_rejection_request_rework_for_target_agent(decision_type: DecisionType) -> None:
    state = create_pending_gate(build_global_state(), GateID.HUMAN_GATEWAY)
    decision = GateDecision(
        gate_id=GateID.HUMAN_GATEWAY,
        decision_type=decision_type,
        reviewer="reviewer@example.com",
        feedback_impact=FeedbackImpact.DOCUMENTATION,
        notes="Documentation needs correction",
    )

    result = apply_gate_decision(state, decision)

    gate = result.gates[GateID.HUMAN_GATEWAY.value]
    assert gate.status == GateStatus.REWORK_REQUESTED
    assert gate.target_agent == AgentName.AGENT_2
    assert result.hitl_log[-1].target_agent == AgentName.AGENT_2
    assert result.rework_instruction is not None


def test_escalation_blocks_run_and_records_decision() -> None:
    state = create_pending_gate(build_global_state(), GateID.HUMAN_GATEWAY)
    decision = GateDecision(
        gate_id=GateID.HUMAN_GATEWAY,
        decision_type=DecisionType.ESCALATE,
        reviewer="reviewer@example.com",
        notes="Needs leadership decision",
    )

    result = apply_gate_decision(state, decision)

    gate = result.gates[GateID.HUMAN_GATEWAY.value]
    assert gate.status == GateStatus.BLOCKED
    assert result.status == RunStatus.BLOCKED
    assert result.hitl_log[-1].decision == DecisionType.ESCALATE


def test_macro_review_gate_preserves_review_phase() -> None:
    state = create_pending_gate(
        build_global_state(current_review_phase=MacroReviewPhase.ARCHITECTURE),
        GateID.MACRO_REVIEW_GATEWAY,
    )

    apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.MACRO_REVIEW_GATEWAY,
            decision_type=DecisionType.APPROVE,
            reviewer="architect@example.com",
        ),
    )

    gate = state.gates[GateID.MACRO_REVIEW_GATEWAY.value]
    assert gate.status == GateStatus.PASSED
    assert gate.review_phase == MacroReviewPhase.ARCHITECTURE
    assert state.hitl_log[-1].review_phase == MacroReviewPhase.ARCHITECTURE


def test_gate_decisions_require_pending_gate() -> None:
    decision = GateDecision(
        gate_id=GateID.HUMAN_GATEWAY,
        decision_type=DecisionType.APPROVE,
        reviewer="reviewer@example.com",
    )

    with pytest.raises(ValueError, match="has not been opened"):
        apply_gate_decision(build_global_state(), decision)
