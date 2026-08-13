from __future__ import annotations

from collections.abc import Callable
from typing import Any, Awaitable

from app.Agents.orchestrator.nodes import (
    agent_1_node,
    agent_2_node,
    agent_3_node,
    agent_4_node,
    agent_5_node,
    completed_node,
    failed_node,
    human_gateway_node,
    macro_review_gateway_node,
)
from app.Agents.orchestrator.routing import (
    NodeName,
    route_after_agent_1,
    route_after_agent_2,
    route_after_agent_3,
    route_after_agent_4,
    route_after_agent_5,
    route_after_human_gateway,
    route_after_macro_review_gateway,
    resolve_node_for_agent,
)
from app.mmis_global_state import AgentName, MMISGlobalState


GraphNode = Callable[[MMISGlobalState], MMISGlobalState | Awaitable[MMISGlobalState]]
RouteFn = Callable[[MMISGlobalState], str]


NODE_WRAPPERS: dict[NodeName, GraphNode] = {
    NodeName.AGENT_1: agent_1_node,
    NodeName.AGENT_2: agent_2_node,
    NodeName.HUMAN_GATEWAY: human_gateway_node,
    NodeName.AGENT_3: agent_3_node,
    NodeName.MACRO_REVIEW_GATEWAY: macro_review_gateway_node,
    NodeName.AGENT_4: agent_4_node,
    NodeName.AGENT_5: agent_5_node,
    NodeName.COMPLETED: completed_node,
    NodeName.FAILED: failed_node,
}


CONDITIONAL_ROUTES: dict[NodeName, RouteFn] = {
    NodeName.AGENT_1: route_after_agent_1,
    NodeName.AGENT_2: route_after_agent_2,
    NodeName.HUMAN_GATEWAY: route_after_human_gateway,
    NodeName.AGENT_3: route_after_agent_3,
    NodeName.MACRO_REVIEW_GATEWAY: route_after_macro_review_gateway,
    NodeName.AGENT_4: route_after_agent_4,
    NodeName.AGENT_5: route_after_agent_5,
}


STATIC_FLOW_EDGES: list[tuple[NodeName, NodeName]] = [
    (NodeName.AGENT_1, NodeName.AGENT_2),
    (NodeName.AGENT_2, NodeName.HUMAN_GATEWAY),
    (NodeName.HUMAN_GATEWAY, NodeName.AGENT_3),
    (NodeName.AGENT_3, NodeName.MACRO_REVIEW_GATEWAY),
    (NodeName.MACRO_REVIEW_GATEWAY, NodeName.AGENT_4),
    (NodeName.AGENT_4, NodeName.MACRO_REVIEW_GATEWAY),
    (NodeName.MACRO_REVIEW_GATEWAY, NodeName.AGENT_5),
    (NodeName.AGENT_5, NodeName.MACRO_REVIEW_GATEWAY),
    (NodeName.MACRO_REVIEW_GATEWAY, NodeName.COMPLETED),
]


def build_orchestrator_graph(
    checkpointer: Any | None = None,
    entry_node: NodeName | AgentName | str | None = None,
) -> Any:
    """Build and compile the MMIS global LangGraph.

    LangGraph is imported lazily so local planning/test environments can import
    this module even before Docker dependencies are installed.
    """

    try:
        from langgraph.graph import END, StateGraph
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "LangGraph is required to build the orchestrator graph. "
            "Install project dependencies or run inside the Docker container."
        ) from exc

    workflow = StateGraph(MMISGlobalState)

    for node_name, node_fn in NODE_WRAPPERS.items():
        workflow.add_node(node_name.value, node_fn)

    workflow.set_entry_point(_entry_node_value(entry_node))

    route_map = _langgraph_route_map(END)
    for node_name, route_fn in CONDITIONAL_ROUTES.items():
        workflow.add_conditional_edges(
            node_name.value,
            route_fn,
            route_map,
        )

    workflow.add_edge(NodeName.COMPLETED.value, END)
    workflow.add_edge(NodeName.FAILED.value, END)

    if checkpointer is not None:
        return workflow.compile(checkpointer=checkpointer)
    return workflow.compile()


def get_graph_node_names() -> list[str]:
    """Return graph node names for tests, docs, and sanity checks."""

    return [node.value for node in NODE_WRAPPERS]


def get_static_flow_edges() -> list[tuple[str, str]]:
    """Return the happy-path flow documented by the global orchestrator."""

    return [(source.value, target.value) for source, target in STATIC_FLOW_EDGES]


def get_entry_node_name(entry_node: NodeName | AgentName | str | None = None) -> str:
    """Resolve a requested graph entry node, defaulting to Agent 1."""

    return _entry_node_value(entry_node)


def _langgraph_route_map(end_marker: Any) -> dict[str, Any]:
    route_map: dict[str, Any] = {
        node.value: node.value
        for node in NODE_WRAPPERS
    }
    route_map[NodeName.END.value] = end_marker
    return route_map


def _entry_node_value(entry_node: NodeName | AgentName | str | None) -> str:
    if entry_node is None:
        return NodeName.AGENT_1.value
    if isinstance(entry_node, NodeName):
        return entry_node.value
    if isinstance(entry_node, AgentName):
        return resolve_node_for_agent(entry_node)

    try:
        return NodeName(entry_node).value
    except ValueError:
        return resolve_node_for_agent(entry_node)
