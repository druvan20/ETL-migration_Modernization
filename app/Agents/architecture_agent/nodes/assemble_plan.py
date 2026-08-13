"""Draft migration plan assembly node for Agent 4."""

from __future__ import annotations

import re

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.Agents.architecture_agent.tools.future_state import selected_target_platform
from app.Agents.architecture_agent.tools.template_renderer import render_migration_plan

logger = get_logger(__name__)


def _source_refs(state: Agent4State) -> dict[str, str]:
    return {
        "manifest_ref": state.get("manifest_ref") or "not provided",
        "analysis_report_ref": state.get("analysis_report_ref") or "not provided",
        "technical_spec_ref": state.get("technical_spec_ref") or "not provided",
        "functional_spec_ref": state.get("functional_spec_ref") or "not provided",
        "tech_function_spec_ref": state.get("tech_function_spec_ref") or "not provided",
        "future_state_brief_ref": state.get("future_state_brief_ref") or "not provided",
        "blueprint_path": state.get("blueprint_path") or "not provided",
    }


def _executive_summary(state: Agent4State) -> str:
    pipeline_count = len(state.get("manifest", {}).get("pipelines", []))
    assignment_count = len(state.get("blueprint", {}).get("job_phase_assignments", []))
    pipeline_label = "pipeline" if pipeline_count == 1 else "pipelines"
    job_label = "job" if assignment_count == 1 else "jobs"
    target_platform = "the Agent 3 target platform"
    future_state_brief = state.get("future_state_brief")
    target_platform = selected_target_platform(future_state_brief, target_platform)

    return (
        f"This draft migration plan organizes {pipeline_count} legacy {pipeline_label} "
        f"and {assignment_count} {job_label} into a four-phase migration path for "
        f"{target_platform}. It uses Agent 3 future-state constraints as the "
        "target architecture boundary and keeps final artifact references pending "
        "until HITL approval."
    )


def _strip_leading_heading(markdown: str, *heading_titles: str) -> str:
    """Remove a duplicated top-level fragment heading before template assembly."""
    text = markdown.lstrip()
    for title in heading_titles:
        pattern = rf"^#{{1,3}}\s+{re.escape(title)}\s*\n+"
        text = re.sub(pattern, "", text, count=1, flags=re.IGNORECASE)
    return text


def assemble_plan(state: Agent4State) -> Agent4State:
    """Assemble the complete draft migration plan Markdown."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "assemble_plan"}
    with log_context(run_id=run_id, node="assemble_plan"):
        logger.info("Starting assemble_plan node.", extra=log_extra)
        required_keys = (
            "blueprint",
            "phased_plan_body_md",
            "implementation_readiness_md",
            "env_topology_md",
            "diagrams_mermaid",
            "safety_md",
        )
        missing = [key for key in required_keys if not state.get(key)]
        if missing:
            raise ValueError(
                "Cannot assemble migration plan; missing state keys: "
                f"{', '.join(missing)}"
            )

        migration_plan_md = render_migration_plan(
            {
                "title": "Agent 4 Migration Plan Draft",
                "run_id": run_id,
                "review_iteration": state.get("review_iteration", 0),
                "executive_summary": _executive_summary(state),
                "blueprint": state["blueprint"],
                "phased_plan_body_md": state["phased_plan_body_md"],
                "implementation_readiness_md": _strip_leading_heading(
                    state["implementation_readiness_md"],
                    "Implementation Readiness Controls",
                ),
                "env_topology_md": _strip_leading_heading(
                    state["env_topology_md"],
                    "Environment Topology",
                ),
                "diagrams_mermaid": state["diagrams_mermaid"],
                "safety_md": _strip_leading_heading(
                    state["safety_md"],
                    "Safety, Rollback, And Validation",
                    "Safety, Rollback, and Validation",
                ),
                "architecture_reasoning_md": state.get("architecture_reasoning_md", ""),
                "source_refs": _source_refs(state),
            }
        )
        logger.info(
            "Completed assemble_plan node with %s characters.",
            len(migration_plan_md),
            extra=log_extra,
        )
        return {"migration_plan_md": migration_plan_md}
