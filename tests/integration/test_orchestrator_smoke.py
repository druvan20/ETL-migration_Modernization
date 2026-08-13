from __future__ import annotations

from app.Agents.orchestrator import graph as orchestrator_graph
from app.Agents.orchestrator.routing import NodeName
from app.mmis_global_state import GateRecord, GateStatus, MacroReviewPhase, MMISGlobalState, RunStatus
from tests.fixtures.global_state_factory import build_global_state


def test_orchestrator_happy_path_with_mocked_agents(monkeypatch, integration_workspace) -> None:
    visited: list[str] = []

    def agent_1(state):
        visited.append("agent_1")
        state.analysis_report_ref = "analysis.json"
        return state

    def agent_2(state):
        visited.append("agent_2")
        state.technical_spec_ref = "technical.md"
        state.functional_spec_ref = "functional.md"
        state.metadata_sidecar_ref = "metadata.json"
        state.tech_function_spec_ref = "technical.md"
        return state

    def human_gateway(state):
        visited.append("human_gateway")
        state.gates["human_gateway"] = GateRecord(
            gate_id="human_gateway",
            status=GateStatus.PASSED,
        )
        return state

    def agent_3(state):
        visited.append("agent_3")
        state.future_state_brief_ref = "future_state.json"
        return state

    def macro_gateway(state):
        visited.append("macro_review_gateway")
        if state.final_artifacts_ref:
            phase = MacroReviewPhase.IMPLEMENTATION
        elif state.build_spec_ref:
            phase = MacroReviewPhase.ARCHITECTURE
        else:
            phase = MacroReviewPhase.FUTURE_STATE
        state.gates["macro_review_gateway"] = GateRecord(
            gate_id="macro_review_gateway",
            status=GateStatus.PASSED,
            review_phase=phase,
        )
        return state

    def agent_4(state):
        visited.append("agent_4")
        state.migration_plan_ref = "migration_plan.md"
        state.build_spec_ref = "build_spec.json"
        return state

    def agent_5(state):
        visited.append("agent_5")
        state.final_artifacts_ref = "final_manifest.json"
        return state

    monkeypatch.setitem(orchestrator_graph.NODE_WRAPPERS, NodeName.AGENT_1, agent_1)
    monkeypatch.setitem(orchestrator_graph.NODE_WRAPPERS, NodeName.AGENT_2, agent_2)
    monkeypatch.setitem(orchestrator_graph.NODE_WRAPPERS, NodeName.HUMAN_GATEWAY, human_gateway)
    monkeypatch.setitem(orchestrator_graph.NODE_WRAPPERS, NodeName.AGENT_3, agent_3)
    monkeypatch.setitem(orchestrator_graph.NODE_WRAPPERS, NodeName.MACRO_REVIEW_GATEWAY, macro_gateway)
    monkeypatch.setitem(orchestrator_graph.NODE_WRAPPERS, NodeName.AGENT_4, agent_4)
    monkeypatch.setitem(orchestrator_graph.NODE_WRAPPERS, NodeName.AGENT_5, agent_5)

    compiled = orchestrator_graph.build_orchestrator_graph()
    final = compiled.invoke(build_global_state(workspace_path=integration_workspace))
    if isinstance(final, dict):
        final = MMISGlobalState.model_validate(final)

    assert final.status == RunStatus.COMPLETED
    assert final.final_artifacts_ref == "final_manifest.json"
    assert visited == [
        "agent_1",
        "agent_2",
        "human_gateway",
        "agent_3",
        "macro_review_gateway",
        "agent_4",
        "macro_review_gateway",
        "agent_5",
        "macro_review_gateway",
    ]
