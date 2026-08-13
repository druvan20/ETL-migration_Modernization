"""Phased migration plan fragment generation for Agent 4."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.Agents.architecture_agent.tools.fs_tools import write_artifact
from app.Agents.architecture_agent.tools.llm_client import invoke_llm
from app.Agents.architecture_agent.tools.llm_model_config import (
    get_llm_task_config,
    record_llm_task_config,
)
from app.Agents.architecture_agent.tools.llm_prompting import (
    build_prompt,
    clean_markdown_response,
    json_block,
)
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt

logger = get_logger(__name__)


def _pipeline_names(manifest: dict[str, Any]) -> dict[str, str]:
    return {
        pipeline.get("pipeline_id"): pipeline.get("name", pipeline.get("pipeline_id"))
        for pipeline in manifest.get("pipelines", [])
    }


def _pipeline_dependencies(manifest: dict[str, Any]) -> dict[str, list[str]]:
    return {
        pipeline.get("pipeline_id"): list(pipeline.get("dependencies", []))
        for pipeline in manifest.get("pipelines", [])
    }


def _future_state_patterns(future_state_brief: Any) -> list[str]:
    if isinstance(future_state_brief, dict):
        patterns = future_state_brief.get("recommended_patterns", [])
        if isinstance(patterns, list):
            return [
                pattern.get("description", str(pattern))
                if isinstance(pattern, dict)
                else str(pattern)
                for pattern in patterns
            ]
    return []


def _deterministic_phased_plan(state: Agent4State) -> str:
    blueprint = state["blueprint"]
    assignments_by_phase: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for assignment in blueprint["job_phase_assignments"]:
        assignments_by_phase[assignment["phase"]].append(assignment)

    pipeline_names = _pipeline_names(state["manifest"])
    dependencies = _pipeline_dependencies(state["manifest"])
    patterns = _future_state_patterns(state.get("future_state_brief"))

    lines = []
    for phase_key, phase in blueprint["phases"].items():
        lines.extend([f"### {phase_key}: {phase['name']}", "", phase["description"], ""])
        if phase_key == "P2" and patterns:
            lines.append("Future-state redesign constraints:")
            lines.extend(f"- {pattern}" for pattern in patterns)
            lines.append("")

        phase_assignments = assignments_by_phase.get(phase_key, [])
        if not phase_assignments:
            lines.extend(["No manifest jobs are directly assigned to this phase.", ""])
            continue

        current_pipeline = None
        for assignment in phase_assignments:
            pipeline_id = assignment["pipeline_id"]
            if pipeline_id != current_pipeline:
                if current_pipeline is not None:
                    lines.append("")
                current_pipeline = pipeline_id
                dep_list = dependencies.get(pipeline_id, [])
                dep_text = ", ".join(dep_list) if dep_list else "none"
                lines.extend(
                    [
                        f"#### {pipeline_names.get(pipeline_id, pipeline_id)}",
                        "",
                        f"- Dependencies: {dep_text}",
                    ]
                )
            lines.append(
                "- "
                f"`{assignment['job_id']}` ({assignment.get('job_type', 'unknown')}): "
                f"{assignment['rationale']}"
            )
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def _llm_phased_plan(state: Agent4State) -> str:
    config = get_llm_task_config("phased_plan")
    prompt = build_prompt(
        load_prompt("phased_plan"),
        [
            json_block("Migration Blueprint", state.get("blueprint")),
            json_block("Manifest", state.get("manifest")),
            json_block("Analyse Code Agent Output", state.get("analysis_report")),
            json_block("Technical Specification", state.get("technical_spec")),
            json_block("Functional Specification", state.get("functional_spec")),
            json_block("Future-State Design Brief", state.get("future_state_brief")),
            json_block(
                "Reviewer Feedback",
                state.get("section_feedback", {}).get("phased_plan"),
            ),
        ],
    )
    response = invoke_llm(
        prompt,
        trace_context=state.get("trace_context"),
        model=config.model,
        reasoning_effort=config.reasoning_effort,
        temperature=config.temperature,
    )
    return clean_markdown_response(str(response))


def generate_phased_plan(state: Agent4State) -> Agent4State:
    """Generate a deterministic phased migration plan Markdown fragment."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "generate_phased_plan"}
    with log_context(run_id=run_id, node="generate_phased_plan"):
        logger.info("Starting generate_phased_plan node.", extra=log_extra)
        if state.get("enable_llm_generation") is False:
            phased_plan_md = _deterministic_phased_plan(state)
            llm_used = False
        else:
            phased_plan_md = _llm_phased_plan(state)
            llm_used = True
        phased_plan_path = Path(state["artifact_dir"]) / "phased_plan_fragment.md"
        write_artifact(phased_plan_path, phased_plan_md)
        logger.info("Completed generate_phased_plan node.", extra=log_extra)
        return {
            "phased_plan_body_md": phased_plan_md,
            "phased_plan_fragment_path": str(phased_plan_path),
            "phased_plan_llm_used": llm_used,
            "llm_task_configs": record_llm_task_config(state, "phased_plan"),
        }
