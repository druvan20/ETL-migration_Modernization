from __future__ import annotations

from app.Agents.architecture_agent import graph


class FakeStateGraph:
    latest = None

    def __init__(self, state_type):
        self.state_type = state_type
        self.nodes = []
        self.edges = []
        self.conditional_edges = []
        FakeStateGraph.latest = self

    def add_node(self, name, func):
        self.nodes.append(name)

    def add_edge(self, start, end):
        self.edges.append((start, end))

    def add_conditional_edges(self, start, route, mapping):
        self.conditional_edges.append((start, route, mapping))

    def compile(self, **kwargs):
        self.compile_kwargs = kwargs
        return self


def test_graph_builder_wires_expected_nodes_and_routes(monkeypatch) -> None:
    monkeypatch.setattr(graph, "StateGraph", FakeStateGraph)
    monkeypatch.setattr(graph, "START", "__start__")
    monkeypatch.setattr(graph, "END", "__end__")

    compiled = graph.build_graph("run-1", interrupt_before=["hitl_review"])

    assert compiled.nodes == [
        "load_inputs",
        "generate_blueprint",
        "generate_phased_plan",
        "generate_env_topology",
        "generate_implementation_readiness",
        "generate_diagrams",
        "generate_safety",
        "generate_architecture_reasoning",
        "assemble_plan",
        "critique_review",
        "persist_review_package",
        "hitl_review",
        "prepare_regeneration",
        "regenerate_selected_sections",
        "generate_build_spec",
        "persist_final_artifacts",
        "update_global_state",
    ]
    assert ("__start__", "load_inputs") in compiled.edges
    assert ("update_global_state", "__end__") in compiled.edges
    assert compiled.conditional_edges[0][0] == "critique_review"
    assert compiled.conditional_edges[1][0] == "hitl_review"
    assert compiled.compile_kwargs["interrupt_before"] == ["hitl_review"]


def test_regenerate_selected_sections_runs_only_requested_generators(monkeypatch, agent4_state) -> None:
    calls = []

    def mark(name):
        def _fn(_state):
            calls.append(name)
            return {f"{name}_updated": True}
        return _fn

    monkeypatch.setattr(graph, "generate_phased_plan", mark("phased_plan"))
    monkeypatch.setattr(graph, "generate_env_topology", mark("env_topology"))
    monkeypatch.setattr(graph, "generate_implementation_readiness", mark("implementation_readiness"))
    monkeypatch.setattr(graph, "generate_diagrams", mark("diagrams"))
    monkeypatch.setattr(graph, "generate_safety", mark("safety"))
    monkeypatch.setattr(graph, "generate_architecture_reasoning", mark("reasoning"))
    monkeypatch.setattr(graph, "assemble_plan", mark("assemble"))

    agent4_state["sections_to_regenerate"] = ["phased_plan", "diagrams"]
    updates = graph.regenerate_selected_sections(agent4_state)

    assert calls == ["phased_plan", "diagrams", "reasoning", "assemble"]
    assert updates["phased_plan_updated"] is True
    assert updates["diagrams_updated"] is True
