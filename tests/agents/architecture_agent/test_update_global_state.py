from __future__ import annotations

from app.Agents.architecture_agent.nodes.update_global_state import update_global_state
from app.mmis_global_state import AgentName, RunStatus


def test_update_global_state_copies_final_refs_and_advances_to_agent5(agent4_state) -> None:
    refs = {
        "adrs_ref": "adrs.md",
        "migration_plan_ref": "plan.md",
        "build_spec_ref": "build.json",
        "architecture_diagram_ref": "architecture.mmd",
        "diagram_ref": "diagrams.json",
        "final_artifacts_ref": "manifest.json",
    }
    agent4_state["output_paths"] = refs

    updates = update_global_state(agent4_state)
    global_state = updates["global_state"]

    for field, value in refs.items():
        assert getattr(global_state, field) == value
    assert global_state.status == RunStatus.GENERATING
    assert global_state.entry_agent == AgentName.AGENT_5
    assert global_state.hitl_log[-1].decision.value == "APPROVE"


def test_update_global_state_appends_failure_when_refs_missing(agent4_state) -> None:
    agent4_state["output_paths"] = {}

    updates = update_global_state(agent4_state)
    global_state = updates["global_state"]

    assert global_state.status == RunStatus.FAILED
    assert global_state.errors[-1].node_name == "agent_4.update_global_state"
    assert "missing final artifact refs" in global_state.errors[-1].message


def test_update_global_state_preserves_review_history_in_run_event(agent4_state) -> None:
    agent4_state["output_paths"] = {
        "adrs_ref": "adrs.md",
        "migration_plan_ref": "plan.md",
        "build_spec_ref": "build.json",
        "architecture_diagram_ref": "architecture.mmd",
        "diagram_ref": "diagrams.json",
        "final_artifacts_ref": "manifest.json",
    }
    agent4_state["review_history"] = [{"iteration": 0, "decision": "REWORK"}]

    updates = update_global_state(agent4_state)
    details = updates["global_state"].pipeline_run_history[-1].details

    assert details["review_history"][0]["decision"] == "REWORK"
    assert details["review_history"][-1]["decision"] == "approved"
