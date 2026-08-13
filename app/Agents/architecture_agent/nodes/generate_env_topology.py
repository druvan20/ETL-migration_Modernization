"""Environment topology fragment generation for Agent 4."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.Agents.architecture_agent.tools.fs_tools import write_artifact
from app.Agents.architecture_agent.tools.future_state import (
    selected_target_platform,
    target_selection_status,
    top_ranked_target_option,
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
)
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt

logger = get_logger(__name__)


def _list_from_brief(brief: Any, key: str) -> list[Any]:
    if isinstance(brief, dict) and isinstance(brief.get(key), list):
        return brief[key]
    return []


def _target_platform(brief: Any) -> str:
    return selected_target_platform(brief)


def _non_functional_targets(brief: Any) -> dict[str, Any]:
    if isinstance(brief, dict) and isinstance(brief.get("non_functional_targets"), dict):
        return brief["non_functional_targets"]
    return {}


def _deterministic_env_topology(state: Agent4State) -> str:
    brief = state.get("future_state_brief")
    services = [str(service) for service in _list_from_brief(brief, "target_services")]
    risks = _list_from_brief(brief, "migration_risks")
    nfrs = _non_functional_targets(brief)
    selection_status = target_selection_status(brief, state.get("target_config", {}))
    candidate = top_ranked_target_option(brief)

    lines = [
        f"### Target Platform: {_target_platform(brief)}",
        "",
        f"Target selection status: `{selection_status}`.",
        "",
        "Agent 3 future-state guidance is the primary constraint for topology decisions.",
        "",
    ]

    if selection_status == "candidate_recommended" and candidate:
        lines.extend(
            [
                "Provider-neutral baseline:",
                "- Keep landing, conformance, publish, orchestration, observability, and governance layers decoupled from provider-specific services until approval.",
                "- Require HITL approval before binding implementation units to concrete service names or sizing.",
                "",
                f"Recommended candidate architecture (NOT APPROVED): {candidate.get('option_name') or candidate.get('platform_family')}",
            ]
        )
        services = [str(service) for service in candidate.get("services", [])]
        if services:
            lines.extend(f"- Candidate service: {service}" for service in services)
        constraints = candidate.get("constraints", [])
        if isinstance(constraints, list) and constraints:
            lines.extend(f"- Candidate constraint: {constraint}" for constraint in constraints)
        lines.append("")

    if services:
        lines.append("Target services:")
        lines.extend(f"- {service}" for service in services)
        lines.append("")

    lines.extend(
        [
            "Topology bands:",
            "- Landing/Bronze zone for immutable source files and file inventory.",
            "- Silver/conformance zone for quality, PII controls, and reusable transformed data.",
            "- Gold/publish zone for business-facing facts, marts, and extracts.",
            "- Orchestration layer for dependency-aware, replayable batch execution.",
            "- Observability layer for row counts, rejection counts, duration, and SLA alerts.",
            "",
            "Governance and access:",
            "- Apply least-privilege IAM or role grants by pipeline and data zone.",
            "- Isolate PII workloads and expose masked or governed downstream outputs.",
            "- Tag datasets using privacy, financial, and operational classifications.",
            "",
        ]
    )

    if nfrs:
        lines.append("Non-functional targets:")
        lines.extend(f"- {key}: {value}" for key, value in nfrs.items())
        lines.append("")

    if risks:
        lines.append("Topology risk controls:")
        for risk in risks:
            if isinstance(risk, dict):
                lines.append(
                    "- "
                    f"{risk.get('severity', 'risk')}: {risk.get('description')} "
                    f"-> {risk.get('mitigation', 'mitigation to be defined')}"
                )
            else:
                lines.append(f"- {risk}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def _llm_env_topology(state: Agent4State) -> str:
    config = get_llm_task_config("env_topology")
    prompt = build_prompt(
        load_prompt("env_topology"),
        [
            json_block("Migration Blueprint", state.get("blueprint")),
            json_block("Target Config", state.get("target_config")),
            json_block("Technical Specification", state.get("technical_spec")),
            json_block("Functional Specification", state.get("functional_spec")),
            json_block("Future-State Design Brief", state.get("future_state_brief")),
            json_block(
                "Reviewer Feedback",
                state.get("section_feedback", {}).get("env_topology"),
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


def generate_env_topology(state: Agent4State) -> Agent4State:
    """Generate an environment topology Markdown fragment."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "generate_env_topology"}
    with log_context(run_id=run_id, node="generate_env_topology"):
        logger.info("Starting generate_env_topology node.", extra=log_extra)
        if state.get("enable_llm_generation") is False:
            env_topology_md = _deterministic_env_topology(state)
            llm_used = False
        else:
            env_topology_md = _llm_env_topology(state)
            llm_used = True
        env_topology_path = Path(state["artifact_dir"]) / "env_topology_fragment.md"
        write_artifact(env_topology_path, env_topology_md)
        logger.info("Completed generate_env_topology node.", extra=log_extra)
        return {
            "env_topology_md": env_topology_md,
            "env_topology_fragment_path": str(env_topology_path),
            "env_topology_llm_used": llm_used,
            "llm_task_configs": record_llm_task_config(state, "env_topology"),
        }
