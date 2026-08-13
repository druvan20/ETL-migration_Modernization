"""Migration blueprint generation node for Agent 4."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.Agents.architecture_agent.tools.fs_tools import write_artifact
from app.Agents.architecture_agent.tools.json_validator import (
    validate_blueprint_against_manifest,
)
from app.Agents.architecture_agent.tools.llm_client import invoke_llm
from app.Agents.architecture_agent.tools.llm_model_config import record_llm_task_config
from app.Agents.architecture_agent.tools.llm_model_config import get_llm_task_config
from app.Agents.architecture_agent.tools.llm_prompting import (
    build_prompt,
    json_block,
    parse_json_object_response,
)
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt

logger = get_logger(__name__)


PHASES: dict[str, dict[str, Any]] = {
    "P1": {
        "name": "Foundation",
        "description": (
            "Prepare target platform foundations, landing zones, governance, "
            "observability, and shared controls before workload migration."
        ),
        "objectives": [
            "Create target landing and governance foundations",
            "Establish orchestration and observability controls",
            "Prepare source-to-target dependency inventory",
        ],
    },
    "P2": {
        "name": "Pipeline Migration",
        "description": (
            "Migrate and redesign legacy ETL jobs according to target-state "
            "architecture guidance."
        ),
        "objectives": [
            "Migrate transformation jobs to target runtime",
            "Apply redesign candidates from the future-state brief",
            "Preserve source-to-target lineage and dependencies",
        ],
    },
    "P3": {
        "name": "Validation",
        "description": (
            "Validate migrated pipelines through reconciliation, quality gates, "
            "parallel runs, and performance checks."
        ),
        "objectives": [
            "Run row-count and business-rule reconciliation",
            "Validate data quality and risk controls",
            "Confirm SLA and scalability targets",
        ],
    },
    "P4": {
        "name": "Cutover",
        "description": (
            "Cut consumers over to approved target outputs and complete operational "
            "handoff and decommissioning activities."
        ),
        "objectives": [
            "Execute consumer cutover",
            "Complete operational handoff",
            "Plan legacy decommissioning after approval",
        ],
    },
}


def _phase_for_job(job: dict[str, Any]) -> tuple[str, str]:
    job_type = str(job.get("type", "")).lower()
    job_name = str(job.get("name", "")).lower()

    if "quality" in job_type or "validate" in job_name:
        return "P3", "Validation and data quality jobs belong in the validation phase."
    if "export" in job_type or "write" in job_name or "publish" in job_name:
        return "P2", "Publish and export jobs are migrated with the core workload."
    if "ingest" in job_type or "land" in job_name or "extract" in job_name:
        return "P1", "Landing and extract jobs prepare target foundations and inputs."
    if "transform" in job_type:
        return "P2", "Transformation and publish jobs are migrated in the core migration phase."

    return "P2", "Defaulted to core migration because the job is workload-specific."


def _manifest_jobs(manifest: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    pipelines = manifest.get("pipelines")
    if not isinstance(pipelines, list) or not pipelines:
        raise ValueError("Manifest must contain a non-empty pipelines list.")

    jobs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for pipeline in pipelines:
        pipeline_jobs = pipeline.get("jobs", [])
        if not isinstance(pipeline_jobs, list):
            raise ValueError(
                f"Manifest pipeline {pipeline.get('pipeline_id')} jobs must be a list."
            )
        for job in pipeline_jobs:
            jobs.append((pipeline, job))
    if not jobs:
        raise ValueError("Manifest must contain at least one job.")
    return jobs


def _deterministic_blueprint(state: Agent4State) -> dict[str, Any]:
    assignments = []
    for pipeline, job in _manifest_jobs(state["manifest"]):
        phase, rationale = _phase_for_job(job)
        assignments.append(
            {
                "pipeline_id": pipeline.get("pipeline_id"),
                "job_id": job.get("job_id"),
                "job_name": job.get("name"),
                "job_type": job.get("type"),
                "phase": phase,
                "rationale": rationale,
            }
        )

    return {
        "blueprint_version": "1.0",
        "phases": PHASES,
        "job_phase_assignments": assignments,
        "future_state_constraints": {
            "source": state.get("future_state_brief_ref"),
            "summary": (
                "Approved target selections, ranked target candidates, scalability "
                "constraints, redesign guidance, and risk constraints are inherited "
                "from Agent 3 future_state_brief. Candidate-only or null platform, "
                "runtime, volume, SLA, and concurrency fields remain HITL-gated."
            ),
        },
    }


def _llm_blueprint(state: Agent4State, seed_blueprint: dict[str, Any]) -> dict[str, Any]:
    config = get_llm_task_config("blueprint")
    prompt = build_prompt(
        load_prompt("blueprint"),
        [
            json_block("Manifest", state.get("manifest")),
            json_block("Analyse Code Agent Output", state.get("analysis_report")),
            json_block("Technical Specification", state.get("technical_spec")),
            json_block("Functional Specification", state.get("functional_spec")),
            json_block("Fallback Combined Spec", state.get("tech_function_spec")),
            json_block("Future-State Design Brief", state.get("future_state_brief")),
            json_block("Required Phase Skeleton", PHASES),
            json_block("Seed Blueprint With Manifest-Exact Assignments", seed_blueprint),
        ],
    )
    response = invoke_llm(
        prompt,
        trace_context=state.get("trace_context"),
        model=config.model,
        reasoning_effort=config.reasoning_effort,
        temperature=config.temperature,
    )
    llm_blueprint = parse_json_object_response(str(response), "Blueprint")
    enriched = dict(seed_blueprint)
    if isinstance(llm_blueprint.get("phases"), dict):
        enriched["phases"] = llm_blueprint["phases"]
    if isinstance(llm_blueprint.get("future_state_constraints"), dict):
        enriched["future_state_constraints"] = llm_blueprint["future_state_constraints"]

    llm_assignments = {
        (assignment.get("pipeline_id"), assignment.get("job_id")): assignment
        for assignment in llm_blueprint.get("job_phase_assignments", [])
        if isinstance(assignment, dict)
    }
    enriched_assignments = []
    for assignment in seed_blueprint["job_phase_assignments"]:
        key = (assignment.get("pipeline_id"), assignment.get("job_id"))
        llm_assignment = llm_assignments.get(key, {})
        updated = dict(assignment)
        if str(llm_assignment.get("rationale") or "").strip():
            updated["rationale"] = str(llm_assignment["rationale"]).strip()
        enriched_assignments.append(updated)
    enriched["job_phase_assignments"] = enriched_assignments
    return enriched


def generate_blueprint(state: Agent4State) -> Agent4State:
    """Generate and persist a deterministic migration blueprint."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "generate_blueprint"}
    with log_context(run_id=run_id, node="generate_blueprint"):
        logger.info("Starting generate_blueprint node.", extra=log_extra)
        seed_blueprint = _deterministic_blueprint(state)
        if state.get("enable_llm_generation") is False:
            blueprint = seed_blueprint
            llm_used = False
        else:
            blueprint = _llm_blueprint(state, seed_blueprint)
            llm_used = True
        validate_blueprint_against_manifest(blueprint, state["manifest"])

        blueprint_path = Path(state["artifact_dir"]) / "migration_blueprint.json"
        write_artifact(blueprint_path, blueprint)
        logger.info(
            "Completed generate_blueprint node with %s assignments.",
            len(blueprint.get("job_phase_assignments", [])),
            extra=log_extra,
        )
        return {
            "blueprint": blueprint,
            "blueprint_path": str(blueprint_path),
            "blueprint_llm_used": llm_used,
            "llm_task_configs": record_llm_task_config(state, "blueprint"),
        }
