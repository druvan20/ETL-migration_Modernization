from __future__ import annotations

import pytest

from app.Agents.orchestrator.config import GateID
from app.Agents.orchestrator.routing import (
    NodeName,
    resolve_node_for_agent,
    route_after_agent_1,
    route_after_agent_2,
    route_after_agent_3,
    route_after_agent_4,
    route_after_agent_5,
    route_after_gate,
    route_after_human_gateway,
    route_after_macro_review_gateway,
    route_after_node,
)
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    GateRecord,
    GateStatus,
    MacroReviewPhase,
    RunStatus,
)
from tests.fixtures.global_state_factory import build_global_state


def _gate(
    gate_id: GateID,
    status: GateStatus,
    *,
    decision: DecisionType | None = None,
    target_agent: AgentName | None = None,
    review_phase: MacroReviewPhase | None = None,
) -> GateRecord:
    return GateRecord(
        gate_id=gate_id.value,
        status=status,
        decision=decision,
        target_agent=target_agent,
        review_phase=review_phase,
    )


def test_agent_routes_follow_static_happy_path() -> None:
    state = build_global_state()

    assert route_after_agent_1(state) == NodeName.AGENT_2.value
    assert route_after_agent_2(state) == NodeName.HUMAN_GATEWAY.value
    assert route_after_agent_3(state) == NodeName.MACRO_REVIEW_GATEWAY.value
    assert route_after_agent_4(state) == NodeName.MACRO_REVIEW_GATEWAY.value
    assert route_after_agent_5(state) == NodeName.MACRO_REVIEW_GATEWAY.value


def test_human_gateway_waits_until_approved_then_routes_to_agent_3() -> None:
    state = build_global_state()
    assert route_after_human_gateway(state) == NodeName.END.value

    state.gates[GateID.HUMAN_GATEWAY.value] = _gate(
        GateID.HUMAN_GATEWAY,
        GateStatus.PENDING,
    )
    assert route_after_human_gateway(state) == NodeName.END.value

    state.gates[GateID.HUMAN_GATEWAY.value] = _gate(
        GateID.HUMAN_GATEWAY,
        GateStatus.PASSED,
    )
    assert route_after_human_gateway(state) == NodeName.AGENT_3.value


@pytest.mark.parametrize(
    ("phase", "expected_node"),
    [
        (MacroReviewPhase.FUTURE_STATE, NodeName.AGENT_4.value),
        (MacroReviewPhase.ARCHITECTURE, NodeName.AGENT_5.value),
        (MacroReviewPhase.IMPLEMENTATION, NodeName.COMPLETED.value),
    ],
)
def test_macro_review_gateway_routes_by_review_phase(
    phase: MacroReviewPhase,
    expected_node: str,
) -> None:
    state = build_global_state(
        gates={
            GateID.MACRO_REVIEW_GATEWAY.value: _gate(
                GateID.MACRO_REVIEW_GATEWAY,
                GateStatus.PASSED,
                review_phase=phase,
            ),
        },
    )

    assert route_after_macro_review_gateway(state) == expected_node


def test_failure_blocked_pending_and_stop_routes() -> None:
    failed = build_global_state(status=RunStatus.FAILED)
    assert route_after_agent_1(failed) == NodeName.FAILED.value

    blocked = build_global_state(status=RunStatus.BLOCKED)
    assert route_after_agent_1(blocked) == NodeName.END.value

    pending = build_global_state(status=RunStatus.PENDING_REVIEW)
    assert route_after_agent_1(pending) == NodeName.END.value

    stop_after_agent_2 = build_global_state(stop_after_agent=AgentName.AGENT_2)
    assert route_after_agent_2(stop_after_agent_2) == NodeName.COMPLETED.value


def test_rework_reject_escalation_and_completed_routes() -> None:
    rework = build_global_state(
        gates={
            GateID.HUMAN_GATEWAY.value: _gate(
                GateID.HUMAN_GATEWAY,
                GateStatus.REWORK_REQUESTED,
                decision=DecisionType.REWORK,
                target_agent=AgentName.AGENT_2,
            ),
        },
    )
    assert route_after_gate(rework, GateID.HUMAN_GATEWAY) == NodeName.AGENT_2.value

    rejected = build_global_state(
        gates={
            GateID.MACRO_GATE_5.value: _gate(
                GateID.MACRO_GATE_5,
                GateStatus.FAILED,
                decision=DecisionType.REJECT,
                target_agent=AgentName.AGENT_5,
            ),
        },
    )
    assert route_after_gate(rejected, GateID.MACRO_GATE_5) == NodeName.AGENT_5.value

    escalated = build_global_state(
        gates={
            GateID.HUMAN_GATEWAY.value: _gate(
                GateID.HUMAN_GATEWAY,
                GateStatus.BLOCKED,
                decision=DecisionType.ESCALATE,
            ),
        },
    )
    assert route_after_gate(escalated, GateID.HUMAN_GATEWAY) == NodeName.END.value

    assert route_after_node(build_global_state(), NodeName.COMPLETED) == NodeName.COMPLETED.value
    assert resolve_node_for_agent(AgentName.AGENT_4) == NodeName.AGENT_4.value
