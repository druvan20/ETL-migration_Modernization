"""LangGraph wiring for the Architecture Agent."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.nodes.assemble_plan import assemble_plan
from app.Agents.architecture_agent.nodes.critique_review import critique_review
from app.Agents.architecture_agent.nodes.generate_blueprint import generate_blueprint
from app.Agents.architecture_agent.nodes.generate_architecture_reasoning import (
    generate_architecture_reasoning,
)
from app.Agents.architecture_agent.nodes.generate_build_spec import generate_build_spec
from app.Agents.architecture_agent.nodes.generate_diagrams import generate_diagrams
from app.Agents.architecture_agent.nodes.generate_env_topology import generate_env_topology
from app.Agents.architecture_agent.nodes.generate_implementation_readiness import (
    generate_implementation_readiness,
)
from app.Agents.architecture_agent.nodes.generate_phased_plan import generate_phased_plan
from app.Agents.architecture_agent.nodes.generate_safety import generate_safety
from app.Agents.architecture_agent.nodes.hitl_review import hitl_review
from app.Agents.architecture_agent.nodes.load_inputs import load_inputs
from app.Agents.architecture_agent.nodes.persist_final_artifacts import (
    persist_final_artifacts,
)
from app.Agents.architecture_agent.nodes.persist_review_package import (
    persist_review_package,
)
from app.Agents.architecture_agent.nodes.prepare_regeneration import prepare_regeneration
from app.Agents.architecture_agent.nodes.route_after_hitl import route_after_hitl
from app.Agents.architecture_agent.nodes.route_after_critique import route_after_critique
from app.Agents.architecture_agent.nodes.update_global_state import update_global_state
from app.Agents.architecture_agent.state import Agent4State

logger = get_logger(__name__)


GlobalStateUpdater = Callable[[Any], Any]


def regenerate_selected_sections(state: Agent4State) -> Agent4State:
    """Regenerate only HITL-rejected sections, then rebuild the review package."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "regenerate_selected_sections"}
    with log_context(run_id=run_id, node="regenerate_selected_sections"):
        sections = set(state.get("sections_to_regenerate", []))
        logger.info(
            "Regenerating selected sections: %s.",
            ", ".join(sorted(sections)) or "none",
            extra=log_extra,
        )

        updates: Agent4State = {}
        working_state: Agent4State = dict(state)
        if "phased_plan" in sections:
            updates.update(generate_phased_plan(working_state))
            working_state.update(updates)
        if "env_topology" in sections:
            updates.update(generate_env_topology(working_state))
            working_state.update(updates)
        if "implementation_readiness" in sections:
            updates.update(generate_implementation_readiness(working_state))
            working_state.update(updates)
        if "diagrams" in sections:
            updates.update(generate_diagrams(working_state))
            working_state.update(updates)
        if "safety" in sections:
            updates.update(generate_safety(working_state))
            working_state.update(updates)

        updates.update(generate_architecture_reasoning(working_state))
        working_state.update(updates)
        updates.update(assemble_plan(working_state))
        logger.info("Completed selected section regeneration.", extra=log_extra)
        return updates


def build_graph(
    run_id: str,
    checkpointer: Any | None = None,
    global_state_updater: GlobalStateUpdater | None = None,
    interrupt_before: list[str] | None = None,
) -> Any:
    """Build and compile the Agent 4 LangGraph workflow."""

    def _update_global_state_node(state: Agent4State) -> Agent4State:
        updates = update_global_state(state)
        if global_state_updater and updates.get("global_state"):
            updater_result = global_state_updater(updates["global_state"])
            if updater_result is not None:
                updates["global_state"] = updater_result
        return updates

    logger.info(
        "Building Agent 4 graph.",
        extra={"run_id": run_id, "node": "build_graph"},
    )
    workflow = StateGraph(Agent4State)

    workflow.add_node("load_inputs", load_inputs)
    workflow.add_node("generate_blueprint", generate_blueprint)
    workflow.add_node("generate_phased_plan", generate_phased_plan)
    workflow.add_node("generate_env_topology", generate_env_topology)
    workflow.add_node(
        "generate_implementation_readiness",
        generate_implementation_readiness,
    )
    workflow.add_node("generate_diagrams", generate_diagrams)
    workflow.add_node("generate_safety", generate_safety)
    workflow.add_node("generate_architecture_reasoning", generate_architecture_reasoning)
    workflow.add_node("assemble_plan", assemble_plan)
    workflow.add_node("critique_review", critique_review)
    workflow.add_node("persist_review_package", persist_review_package)
    workflow.add_node("hitl_review", hitl_review)
    workflow.add_node("prepare_regeneration", prepare_regeneration)
    workflow.add_node("regenerate_selected_sections", regenerate_selected_sections)
    workflow.add_node("generate_build_spec", generate_build_spec)
    workflow.add_node("persist_final_artifacts", persist_final_artifacts)
    workflow.add_node("update_global_state", _update_global_state_node)

    workflow.add_edge(START, "load_inputs")
    workflow.add_edge("load_inputs", "generate_blueprint")
    workflow.add_edge("generate_blueprint", "generate_phased_plan")
    workflow.add_edge("generate_phased_plan", "generate_env_topology")
    workflow.add_edge("generate_env_topology", "generate_implementation_readiness")
    workflow.add_edge("generate_implementation_readiness", "generate_diagrams")
    workflow.add_edge("generate_diagrams", "generate_safety")
    workflow.add_edge("generate_safety", "generate_architecture_reasoning")
    workflow.add_edge("generate_architecture_reasoning", "assemble_plan")
    workflow.add_edge("assemble_plan", "critique_review")
    workflow.add_conditional_edges(
        "critique_review",
        route_after_critique,
        {
            "approved": "persist_review_package",
            "rejected": "regenerate_selected_sections",
        },
    )
    workflow.add_edge("persist_review_package", "hitl_review")
    workflow.add_conditional_edges(
        "hitl_review",
        route_after_hitl,
        {
            "approved": "generate_build_spec",
            "rejected": "prepare_regeneration",
            "paused": END,
        },
    )
    workflow.add_edge("prepare_regeneration", "regenerate_selected_sections")
    workflow.add_edge("regenerate_selected_sections", "critique_review")
    workflow.add_edge("generate_build_spec", "persist_final_artifacts")
    workflow.add_edge("persist_final_artifacts", "update_global_state")
    workflow.add_edge("update_global_state", END)

    return workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=interrupt_before,
    )
