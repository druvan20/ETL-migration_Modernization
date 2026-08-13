from __future__ import annotations

from app.Agents.orchestrator.bootstrap import BootstrapOptions, get_entry_node_for_state, create_initial_state
from app.Agents.orchestrator.config import OrchestratorConfig
from app.Agents.orchestrator.graph import get_entry_node_name, get_graph_node_names, get_static_flow_edges
from app.Agents.orchestrator.routing import NodeName
from app.mmis_global_state import AgentName


def test_orchestrator_graph_exposes_expected_node_names() -> None:
    assert set(get_graph_node_names()) == {
        "agent_1",
        "agent_2",
        "human_gateway",
        "agent_3",
        "macro_review_gateway",
        "agent_4",
        "agent_5",
        "completed",
        "failed",
    }


def test_orchestrator_graph_default_entry_node_is_agent_1() -> None:
    assert get_entry_node_name() == "agent_1"


def test_orchestrator_graph_resolves_custom_entry_nodes(tmp_path) -> None:
    config = OrchestratorConfig(workspace_root=tmp_path)
    state = create_initial_state(
        BootstrapOptions(run_id="run-001", entry_agent=AgentName.AGENT_4),
        config=config,
    )

    assert get_entry_node_name(NodeName.AGENT_3) == "agent_3"
    assert get_entry_node_name(AgentName.AGENT_4) == "agent_4"
    assert get_entry_node_name("agent_5") == "agent_5"
    assert get_entry_node_for_state(state) == "agent_4"


def test_orchestrator_graph_documents_static_happy_path_edges() -> None:
    assert get_static_flow_edges() == [
        ("agent_1", "agent_2"),
        ("agent_2", "human_gateway"),
        ("human_gateway", "agent_3"),
        ("agent_3", "macro_review_gateway"),
        ("macro_review_gateway", "agent_4"),
        ("agent_4", "macro_review_gateway"),
        ("macro_review_gateway", "agent_5"),
        ("agent_5", "macro_review_gateway"),
        ("macro_review_gateway", "completed"),
    ]