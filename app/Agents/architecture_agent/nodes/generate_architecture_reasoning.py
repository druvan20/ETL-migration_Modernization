"""LLM-backed architecture reasoning generation for Agent 4."""

from __future__ import annotations

from pathlib import Path

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.Agents.architecture_agent.tools.fs_tools import write_artifact
from app.Agents.architecture_agent.tools.future_state import (
    selected_target_platform,
    target_selection_status,
)
from app.Agents.architecture_agent.tools.llm_client import invoke_llm
from app.Agents.architecture_agent.tools.llm_model_config import (
    get_llm_task_config,
    record_llm_task_config,
)
from app.Agents.architecture_agent.tools.llm_prompting import (
    build_prompt,
    clean_markdown_response,
    json_block,
    markdown_block,
)
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt

logger = get_logger(__name__)

def _build_prompt(state: Agent4State) -> str:
    feedback = state.get("section_feedback", {})
    return build_prompt(
        load_prompt("architecture_reasoning"),
        [
            json_block("Manifest", state.get("manifest")),
            json_block("Analyse Code Agent Output", state.get("analysis_report")),
            json_block("Technical Specification", state.get("technical_spec")),
            json_block("Functional Specification", state.get("functional_spec")),
            json_block("Future-State Design Brief", state.get("future_state_brief")),
            json_block("Migration Blueprint", state.get("blueprint")),
            markdown_block("Phased Plan Draft Fragment", state.get("phased_plan_body_md", "")),
            markdown_block("Environment Topology Draft Fragment", state.get("env_topology_md", "")),
            markdown_block("Safety Draft Fragment", state.get("safety_md", "")),
            json_block("Reviewer Feedback", feedback),
        ],
    )


def _disabled_reasoning(state: Agent4State) -> str:
    target_platform = selected_target_platform(state.get("future_state_brief"))
    selection_status = target_selection_status(
        state.get("future_state_brief"),
        state.get("target_config", {}),
    )
    return (
        "### Architecture Reasoning Summary\n\n"
        f"LLM architecture reasoning was disabled for this run. The deterministic "
        f"plan still uses Agent 3 future-state guidance for {target_platform} "
        f"with target selection status `{selection_status}`, "
        "Agent 2 specifications for implementation mapping, and Agent 1 analysis "
        "for pipeline and job coverage.\n"
    )


def generate_architecture_reasoning(state: Agent4State) -> Agent4State:
    """Generate and persist LLM architecture reasoning notes."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "generate_architecture_reasoning"}
    with log_context(run_id=run_id, node="generate_architecture_reasoning"):
        logger.info("Starting generate_architecture_reasoning node.", extra=log_extra)
        if state.get("enable_llm_generation") is False:
            architecture_reasoning_md = _disabled_reasoning(state)
            llm_used = False
            llm_config = get_llm_task_config("architecture_reasoning")
            logger.info("LLM generation disabled for architecture reasoning.", extra=log_extra)
        else:
            llm_config = get_llm_task_config("architecture_reasoning")
            response = invoke_llm(
                _build_prompt(state),
                trace_context=state.get("trace_context"),
                model=llm_config.model,
                reasoning_effort=llm_config.reasoning_effort,
                temperature=llm_config.temperature,
            )
            architecture_reasoning_md = clean_markdown_response(str(response))
            llm_used = True

        reasoning_path = Path(state["artifact_dir"]) / "architecture_reasoning.md"
        write_artifact(reasoning_path, architecture_reasoning_md)
        logger.info(
            "Completed generate_architecture_reasoning node with llm_used=%s.",
            llm_used,
            extra=log_extra,
        )
        return {
            "architecture_reasoning_md": architecture_reasoning_md,
            "architecture_reasoning_path": str(reasoning_path),
            "llm_used": llm_used,
            "llm_model": llm_config.model,
            "llm_reasoning_effort": llm_config.reasoning_effort,
            "llm_task_configs": record_llm_task_config(state, "architecture_reasoning"),
        }
