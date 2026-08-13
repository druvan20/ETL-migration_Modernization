"""Mermaid diagram generation for Agent 4."""

from __future__ import annotations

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
    json_block,
    markdown_block,
    parse_json_object_response,
)
from app.Agents.architecture_agent.tools.mermaid_validator import validate_mermaid
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt

logger = get_logger(__name__)


def _safe_id(value: Any) -> str:
    text = "".join(ch if ch.isalnum() else "_" for ch in str(value))
    return text.strip("_") or "node"


def _phase_jobs(state: Agent4State, phase_key: str) -> list[dict[str, Any]]:
    return [
        assignment
        for assignment in state["blueprint"]["job_phase_assignments"]
        if assignment["phase"] == phase_key
    ]


def _overview_diagram(state: Agent4State) -> str:
    lines = [
        "flowchart LR",
        "    Legacy[Legacy ETL Sources] --> Landing[Target Landing Zone]",
        "    Landing --> Processing[Target Processing Layer]",
        "    Processing --> Publish[Curated Outputs]",
        "    Governance[Governance And Observability] -. controls .-> Landing",
        "    Governance -. controls .-> Processing",
        "    Governance -. controls .-> Publish",
    ]
    for pipeline in state["manifest"].get("pipelines", []):
        pipeline_id = _safe_id(pipeline.get("pipeline_id"))
        label = pipeline.get("name", pipeline.get("pipeline_id"))
        lines.append(f"    Legacy --> {pipeline_id}[{label}]")
        lines.append(f"    {pipeline_id} --> Processing")
    return "\n".join(lines)


def _phase_diagram(state: Agent4State, phase_key: str) -> str:
    phase = state["blueprint"]["phases"][phase_key]
    lines = [
        "flowchart LR",
        f"    Start[{phase_key}: {phase['name']}] --> Gate[Phase Controls]",
    ]
    jobs = _phase_jobs(state, phase_key)
    if not jobs:
        lines.append("    Gate --> NoJobs[No directly assigned manifest jobs]")
        return "\n".join(lines)

    previous = "Gate"
    for assignment in jobs:
        job_node = _safe_id(f"{phase_key}_{assignment['pipeline_id']}_{assignment['job_id']}")
        label = f"{assignment['pipeline_id']} / {assignment['job_id']}"
        lines.append(f"    {previous} --> {job_node}[{label}]")
        previous = job_node
    lines.append(f"    {previous} --> Complete[Phase Complete]")
    return "\n".join(lines)


def _deterministic_diagrams(state: Agent4State) -> dict[str, str]:
    return {
        "architecture_overview": _overview_diagram(state),
        "phase_P1": _phase_diagram(state, "P1"),
        "phase_P2": _phase_diagram(state, "P2"),
        "phase_P3": _phase_diagram(state, "P3"),
        "phase_P4": _phase_diagram(state, "P4"),
    }


def _llm_diagrams(state: Agent4State) -> dict[str, str]:
    config = get_llm_task_config("diagrams")
    prompt = build_prompt(
        load_prompt("diagrams"),
        [
            json_block("Migration Blueprint", state.get("blueprint")),
            json_block("Manifest", state.get("manifest")),
            json_block("Future-State Design Brief", state.get("future_state_brief")),
            markdown_block("Environment Topology", state.get("env_topology_md", "")),
            markdown_block("Phased Plan", state.get("phased_plan_body_md", "")),
            markdown_block(
                "Implementation Readiness Controls",
                state.get("implementation_readiness_md", ""),
            ),
            json_block(
                "Reviewer Feedback",
                state.get("section_feedback", {}).get("diagrams"),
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
    parsed = parse_json_object_response(str(response), "Diagrams")
    return {key: str(value) for key, value in parsed.items()}


def generate_diagrams(state: Agent4State) -> Agent4State:
    """Generate and validate deterministic Mermaid diagrams."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "generate_diagrams"}
    with log_context(run_id=run_id, node="generate_diagrams"):
        logger.info("Starting generate_diagrams node.", extra=log_extra)
        feedback = state.get("section_feedback", {}).get("diagrams")
        if feedback:
            logger.info("Diagram reviewer feedback present: %s", feedback, extra=log_extra)

        if state.get("enable_llm_generation") is False:
            diagrams = _deterministic_diagrams(state)
            llm_used = False
        else:
            diagrams = _llm_diagrams(state)
            llm_used = True
        validated = {
            key: validate_mermaid(diagram)
            for key, diagram in diagrams.items()
        }
        required_keys = {
            "architecture_overview",
            "phase_P1",
            "phase_P2",
            "phase_P3",
            "phase_P4",
        }
        if set(validated) != required_keys:
            raise ValueError(
                "Diagrams must contain exactly these keys: "
                f"{', '.join(sorted(required_keys))}."
            )

        diagrams_path = Path(state["artifact_dir"]) / "diagrams_fragment.json"
        write_artifact(diagrams_path, validated)
        logger.info("Completed generate_diagrams node.", extra=log_extra)
        return {
            "diagrams_mermaid": validated,
            "diagrams_fragment_path": str(diagrams_path),
            "diagrams_llm_used": llm_used,
            "llm_task_configs": record_llm_task_config(state, "diagrams"),
        }
