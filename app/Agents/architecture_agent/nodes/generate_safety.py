"""Safety, rollback, and validation fragment generation for Agent 4."""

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
    clean_markdown_response,
    json_block,
    markdown_block,
)
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt

logger = get_logger(__name__)


def _migration_risks(future_state_brief: Any) -> list[dict[str, Any]]:
    if not isinstance(future_state_brief, dict):
        return []

    risks = future_state_brief.get("migration_risks", [])
    if not isinstance(risks, list):
        return []

    normalized = []
    for index, risk in enumerate(risks, start=1):
        if isinstance(risk, dict):
            normalized.append(risk)
        else:
            normalized.append(
                {
                    "risk_id": f"risk_{index}",
                    "description": str(risk),
                    "severity": "unknown",
                    "mitigation": "Define mitigation during detailed planning.",
                }
            )
    return normalized


def _phase_assignments(state: Agent4State, phase_key: str) -> list[dict[str, Any]]:
    return [
        assignment
        for assignment in state["blueprint"]["job_phase_assignments"]
        if assignment["phase"] == phase_key
    ]


def _risk_lines(risks: list[dict[str, Any]]) -> list[str]:
    if not risks:
        return ["- No Agent 3 migration risks were provided; require manual review."]

    return [
        "- "
        f"{risk.get('severity', 'unknown').upper()}: "
        f"{risk.get('description', 'Risk description missing')} "
        f"Mitigation: {risk.get('mitigation', 'Mitigation missing')}"
        for risk in risks
    ]


def _deterministic_safety(state: Agent4State) -> str:
    risks = _migration_risks(state.get("future_state_brief"))

    lines = [
        "### Agent 3 Risk Priorities",
        "",
        *_risk_lines(risks),
        "",
    ]

    for phase_key, phase in state["blueprint"]["phases"].items():
        assignments = _phase_assignments(state, phase_key)
        job_refs = [
            f"{assignment['pipeline_id']}/{assignment['job_id']}"
            for assignment in assignments
        ]
        job_text = ", ".join(job_refs) if job_refs else "phase-level controls only"

        lines.extend(
            [
                f"### {phase_key}: {phase['name']} Safety And Rollback",
                "",
                f"Scope: {job_text}.",
                "",
                "Validation checkpoints:",
                "- Confirm source inventory, row counts, rejected counts, and runtime metrics are captured.",
                "- Compare target outputs against legacy outputs for the assigned scope.",
                "- Validate Agent 3 target-state constraints before proceeding to the next phase.",
                "",
                "Rollback procedure:",
                "- Stop promotion of target outputs for the affected phase.",
                "- Keep legacy schedule active until reconciliation and reviewer gates pass.",
                "- Restore consumers to the last approved legacy output if target validation fails.",
                "",
                "Block cutover when:",
                "- High-severity Agent 3 risks are unresolved.",
                "- Reconciliation differences are unexplained.",
                "- Observability metrics or audit artifacts are missing.",
                "",
            ]
        )

    return "\n".join(lines).strip() + "\n"


def _llm_safety(state: Agent4State) -> str:
    config = get_llm_task_config("safety")
    prompt = build_prompt(
        load_prompt("safety"),
        [
            json_block("Migration Blueprint", state.get("blueprint")),
            markdown_block("Phased Migration Plan", state.get("phased_plan_body_md", "")),
            markdown_block(
                "Implementation Readiness Controls",
                state.get("implementation_readiness_md", ""),
            ),
            json_block("Future-State Design Brief", state.get("future_state_brief")),
            json_block("Analyse Code Agent Output", state.get("analysis_report")),
            json_block(
                "Reviewer Feedback",
                state.get("section_feedback", {}).get("safety"),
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


def generate_safety(state: Agent4State) -> Agent4State:
    """Generate safety, rollback, and validation checkpoints."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "generate_safety"}
    with log_context(run_id=run_id, node="generate_safety"):
        logger.info("Starting generate_safety node.", extra=log_extra)
        if state.get("enable_llm_generation") is False:
            safety_md = _deterministic_safety(state)
            llm_used = False
        else:
            safety_md = _llm_safety(state)
            llm_used = True
        safety_path = Path(state["artifact_dir"]) / "safety_fragment.md"
        write_artifact(safety_path, safety_md)
        logger.info("Completed generate_safety node.", extra=log_extra)
        return {
            "safety_md": safety_md,
            "safety_fragment_path": str(safety_path),
            "safety_llm_used": llm_used,
            "llm_task_configs": record_llm_task_config(state, "safety"),
        }
