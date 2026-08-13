from __future__ import annotations

from enum import Enum

from app.Agents.orchestrator.config import GateID
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    GateRecord,
    GateStatus,
    MacroReviewPhase,
    MMISGlobalState,
    RunStatus,
)


class NodeName(str, Enum):
    INGESTION = "ingestion"
    AGENT_1 = "agent_1"
    AGENT_2 = "agent_2"
    HUMAN_GATEWAY = "human_gateway"
    AGENT_3 = "agent_3"
    MACRO_REVIEW_GATEWAY = "macro_review_gateway"
    MACRO_GATE_3 = "macro_gate_3"
    AGENT_4 = "agent_4"
    MACRO_GATE_4 = "macro_gate_4"
    AGENT_5 = "agent_5"
    MACRO_GATE_5 = "macro_gate_5"
    COMPLETED = "completed"
    FAILED = "failed"
    END = "__end__"


AGENT_TO_NODE: dict[AgentName, NodeName] = {
    AgentName.INGESTION: NodeName.AGENT_1,
    AgentName.AGENT_1: NodeName.AGENT_1,
    AgentName.AGENT_2: NodeName.AGENT_2,
    AgentName.AGENT_3: NodeName.AGENT_3,
    AgentName.AGENT_4: NodeName.AGENT_4,
    AgentName.AGENT_5: NodeName.AGENT_5,
    AgentName.COMPLETED: NodeName.COMPLETED,
    AgentName.FAILED: NodeName.FAILED,
}

NEXT_AFTER_NODE: dict[NodeName, NodeName] = {
    NodeName.AGENT_1: NodeName.AGENT_2,
    NodeName.AGENT_2: NodeName.HUMAN_GATEWAY,
    NodeName.AGENT_3: NodeName.MACRO_REVIEW_GATEWAY,
    NodeName.AGENT_4: NodeName.MACRO_REVIEW_GATEWAY,
    NodeName.AGENT_5: NodeName.MACRO_REVIEW_GATEWAY,
}

APPROVED_GATE_ROUTES: dict[GateID, NodeName] = {
    GateID.HUMAN_GATEWAY: NodeName.AGENT_3,
    GateID.MACRO_REVIEW_GATEWAY: NodeName.MACRO_REVIEW_GATEWAY,
    GateID.AGENT_4_REVIEW: NodeName.AGENT_4,
    GateID.MACRO_GATE_3: NodeName.AGENT_4,
    GateID.MACRO_GATE_4: NodeName.AGENT_5,
    GateID.MACRO_GATE_5: NodeName.COMPLETED,
}


def route_after_ingestion(state: MMISGlobalState) -> str:
    """Compatibility route; ingestion now enters through Agent 1."""

    return route_after_node(state, NodeName.AGENT_1)


def route_after_agent_1(state: MMISGlobalState) -> str:
    return route_after_node(state, NodeName.AGENT_1)


def route_after_agent_2(state: MMISGlobalState) -> str:
    return route_after_node(state, NodeName.AGENT_2)


def route_after_agent_3(state: MMISGlobalState) -> str:
    return route_after_node(state, NodeName.AGENT_3)


def route_after_agent_4(state: MMISGlobalState) -> str:
    return route_after_node(state, NodeName.AGENT_4)


def route_after_agent_5(state: MMISGlobalState) -> str:
    return route_after_node(state, NodeName.AGENT_5)


def route_after_human_gateway(state: MMISGlobalState) -> str:
    return route_after_gate(state, GateID.HUMAN_GATEWAY)


def route_after_macro_review_gateway(state: MMISGlobalState) -> str:
    return route_after_gate(state, GateID.MACRO_REVIEW_GATEWAY)


def route_after_macro_gate_3(state: MMISGlobalState) -> str:
    return route_after_gate(state, GateID.MACRO_GATE_3)


def route_after_macro_gate_4(state: MMISGlobalState) -> str:
    return route_after_gate(state, GateID.MACRO_GATE_4)


def route_after_macro_gate_5(state: MMISGlobalState) -> str:
    return route_after_gate(state, GateID.MACRO_GATE_5)


def route_after_node(state: MMISGlobalState, current_node: NodeName | str) -> str:
    """Route from a normal node to the next node, terminal, or dev stop."""

    if state.status == RunStatus.FAILED:
        return NodeName.FAILED.value
    if state.status == RunStatus.BLOCKED:
        return NodeName.END.value
    if state.status == RunStatus.PENDING_REVIEW:
        return NodeName.END.value

    node = NodeName(current_node)
    if _should_stop_after(state, node):
        return NodeName.COMPLETED.value

    return NEXT_AFTER_NODE.get(node, NodeName.COMPLETED).value


def route_after_gate(state: MMISGlobalState, gate_id: GateID | str) -> str:
    """Route from a global HITL gate based on human decision state."""

    gate = _get_gate(state, gate_id)
    if gate is None:
        return NodeName.END.value

    if gate.status == GateStatus.PENDING:
        return NodeName.END.value
    if gate.status == GateStatus.PASSED:
        if GateID(gate_id) == GateID.MACRO_REVIEW_GATEWAY:
            return _route_approved_macro_review(gate).value
        return APPROVED_GATE_ROUTES[GateID(gate_id)].value
    if gate.status == GateStatus.BLOCKED:
        return NodeName.END.value

    if gate.status in {GateStatus.REWORK_REQUESTED, GateStatus.FAILED}:
        return _route_failed_gate(gate)

    return NodeName.FAILED.value


def resolve_node_for_agent(agent_name: AgentName | str) -> str:
    """Return the graph node name for an agent enum/string."""

    agent = AgentName(agent_name)
    return AGENT_TO_NODE[agent].value


def _route_failed_gate(gate: GateRecord) -> str:
    if gate.decision in {DecisionType.REWORK, DecisionType.REJECT} and gate.target_agent:
        return resolve_node_for_agent(gate.target_agent)
    if gate.decision == DecisionType.ESCALATE:
        return NodeName.END.value
    return NodeName.FAILED.value


def _route_approved_macro_review(gate: GateRecord) -> NodeName:
    route_by_phase = {
        MacroReviewPhase.FUTURE_STATE: NodeName.AGENT_4,
        MacroReviewPhase.ARCHITECTURE: NodeName.AGENT_5,
        MacroReviewPhase.IMPLEMENTATION: NodeName.COMPLETED,
    }
    if gate.review_phase is None:
        return NodeName.FAILED
    return route_by_phase[gate.review_phase]


def _get_gate(state: MMISGlobalState, gate_id: GateID | str) -> GateRecord | None:
    gate = GateID(gate_id)
    return state.gates.get(gate.value)


def _should_stop_after(state: MMISGlobalState, node: NodeName) -> bool:
    if state.stop_after_agent is None:
        return False
    return resolve_node_for_agent(state.stop_after_agent) == node.value
