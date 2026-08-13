"""Agent 5 build specification generation for Agent 4."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.Agents.architecture_agent.tools.fs_tools import write_artifact
from app.Agents.architecture_agent.tools.future_state import selected_target_platform
from app.Agents.architecture_agent.tools.json_validator import validate_build_spec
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
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt

logger = get_logger(__name__)


def _target_platform(state: Agent4State) -> str:
    return selected_target_platform(state.get("future_state_brief"))


def _target_services(state: Agent4State) -> list[str]:
    future_state_brief = state.get("future_state_brief")
    if isinstance(future_state_brief, dict):
        services = future_state_brief.get("target_services", [])
        if isinstance(services, list):
            return [str(service) for service in services]
    return []


def _target_component_map(state: Agent4State) -> dict[tuple[str, str], str]:
    component_map: dict[tuple[str, str], str] = {}
    canonical_inputs = state.get("canonical_inputs")
    mapping_source = None
    if isinstance(canonical_inputs, dict):
        mapping_source = canonical_inputs.get("pipeline_technical_mapping")
    if not isinstance(mapping_source, list):
        technical_spec = state.get("technical_spec")
        if not isinstance(technical_spec, dict):
            return component_map
        mapping_source = technical_spec.get("pipeline_technical_mapping", [])

    for pipeline_mapping in mapping_source:
        if not isinstance(pipeline_mapping, dict):
            continue
        pipeline_id = pipeline_mapping.get("pipeline_id")
        for target_job in pipeline_mapping.get("target_jobs", []):
            if not isinstance(target_job, dict):
                continue
            component_map[(pipeline_id, target_job.get("job_id"))] = target_job.get(
                "target_component",
                "Target component to be detailed by Agent 5",
            )
    return component_map


def _acceptance_criteria_map(state: Agent4State) -> dict[str, list[str]]:
    functional_spec = state.get("functional_spec")
    criteria_map: dict[str, list[str]] = {}
    if not isinstance(functional_spec, dict):
        return criteria_map

    for capability in functional_spec.get("business_capabilities", []):
        criteria = capability.get("acceptance_criteria", [])
        if not isinstance(criteria, list):
            criteria = []
        for pipeline_id in capability.get("source_pipelines", []):
            criteria_map.setdefault(pipeline_id, []).extend(str(item) for item in criteria)
    return criteria_map


def _canonical_rows(state: Agent4State, key: str) -> list[dict[str, Any]]:
    canonical_inputs = state.get("canonical_inputs")
    if not isinstance(canonical_inputs, dict):
        return []
    value = canonical_inputs.get(key)
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _source_files_for_job(state: Agent4State, job_id: str) -> list[str]:
    refs: list[str] = []
    manifest = state.get("manifest", {})
    for pipeline in manifest.get("pipelines", []):
        if not isinstance(pipeline, dict):
            continue
        for job in pipeline.get("jobs", []):
            if not isinstance(job, dict) or str(job.get("job_id")) != str(job_id):
                continue
            refs.extend(str(ref) for ref in job.get("source_refs", []) if ref)
    return list(dict.fromkeys(refs))


def _step_ids(state: Agent4State) -> list[str]:
    ids: list[str] = []
    for step in _canonical_rows(state, "transformation_step_catalog"):
        step_id = step.get("step_id") or step.get("step") or step.get("id")
        if step_id:
            ids.append(str(step_id))
    return list(dict.fromkeys(ids))


def _business_rule_ids(state: Agent4State) -> list[str]:
    ids: list[str] = []
    for rule in _canonical_rows(state, "business_rules"):
        rule_id = rule.get("rule_id") or rule.get("id")
        if rule_id:
            ids.append(str(rule_id))
    return list(dict.fromkeys(ids))


def _schema_refs(state: Agent4State) -> list[str]:
    refs: list[str] = []
    for schema in _canonical_rows(state, "schema_definitions"):
        ref = schema.get("table") or schema.get("name") or schema.get("schema_id") or schema.get("file_path")
        if ref:
            refs.append(str(ref))
    return list(dict.fromkeys(refs))


def _pipeline_dependencies(state: Agent4State) -> list[dict[str, Any]]:
    dependencies = []
    for pipeline in state.get("manifest", {}).get("pipelines", []):
        pipeline_id = pipeline.get("pipeline_id")
        for dependency in pipeline.get("dependencies", []):
            dependencies.append(
                {
                    "from_pipeline_id": dependency,
                    "to_pipeline_id": pipeline_id,
                    "dependency_type": "pipeline_order",
                }
            )
    return dependencies


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _deterministic_build_spec(state: Agent4State) -> dict[str, Any]:
    component_map = _target_component_map(state)
    criteria_map = _acceptance_criteria_map(state)
    target_services = _target_services(state)
    target_platform = _target_platform(state)
    transformation_step_ids = _step_ids(state)
    business_rule_ids = _business_rule_ids(state)
    schema_refs = _schema_refs(state)
    target_pending = not target_platform
    implementation_units = []

    for assignment in state["blueprint"]["job_phase_assignments"]:
        pipeline_id = assignment["pipeline_id"]
        job_id = assignment["job_id"]
        target_component = component_map.get(
            (pipeline_id, job_id),
            "Target component to be detailed by Agent 5",
        )
        implementation_units.append(
            {
                "unit_id": f"{pipeline_id}__{job_id}",
                "pipeline_id": pipeline_id,
                "phase": assignment["phase"],
                "description": (
                    f"Implement {job_id} for pipeline {pipeline_id} using "
                    f"{target_component}."
                ),
                "source_jobs": [job_id],
                "source_files": _source_files_for_job(state, job_id),
                "transformation_step_ids": transformation_step_ids,
                "business_rule_ids": business_rule_ids,
                "schema_refs": schema_refs,
                "target_components": [target_component],
                "target_services": target_services,
                "expected_artifact_types": [
                    "target_pipeline_code",
                    "configuration",
                    "unit_tests",
                    "reconciliation_checks",
                ],
                "inputs": [assignment.get("job_type", "legacy_job")],
                "outputs": [target_component],
                "implementation_prerequisites": [
                    "Approved migration blueprint",
                    "Approved migration plan",
                ],
                "hitl_prerequisites": (
                    ["Final target platform approval is required before implementation."]
                    if target_pending
                    else []
                ),
                "acceptance_criteria": criteria_map.get(
                    pipeline_id,
                    ["Generated implementation satisfies approved migration plan."],
                ),
                "validation_checks": [
                    "Generated artifacts compile or parse successfully.",
                    "Source and target row counts reconcile by pipeline, job, and business date.",
                    "Business rules and schema contracts are covered by automated checks.",
                ],
            }
        )

    return {
        "build_spec_version": "1.0",
        "target_platform": target_platform,
        "implementation_units": implementation_units,
        "dependencies": _pipeline_dependencies(state),
        "validation_plan": {
            "unit_tests": [
                "Validate generated assets compile or parse successfully.",
                "Validate required runtime parameters are present.",
            ],
            "integration_tests": [
                "Run each pipeline with fixture inputs in dependency order.",
                "Confirm orchestration emits audit metrics for each job.",
            ],
            "reconciliation_checks": [
                "Compare source and target row counts by pipeline and business date.",
                "Validate Agent 3 risk mitigations before production cutover.",
            ],
        },
        "source_refs": {
            "migration_plan_ref": state.get("output_paths", {}).get("migration_plan_ref"),
            "technical_spec_ref": state.get("technical_spec_ref"),
            "functional_spec_ref": state.get("functional_spec_ref"),
            "tech_function_spec_ref": state.get("tech_function_spec_ref"),
            "future_state_brief_ref": state.get("future_state_brief_ref"),
            "blueprint_ref": state.get("blueprint_path"),
        },
    }


def _llm_build_spec(state: Agent4State, seed_build_spec: dict[str, Any]) -> dict[str, Any]:
    config = get_llm_task_config("build_spec")
    prompt = build_prompt(
        load_prompt("build_spec"),
        [
            json_block("Seed Build Spec To Enrich", seed_build_spec),
            json_block("Migration Blueprint", state.get("blueprint")),
            markdown_block("Approved Migration Plan", state.get("migration_plan_md", "")),
            markdown_block(
                "Implementation Readiness Controls",
                state.get("implementation_readiness_md", ""),
            ),
            json_block("Technical Specification", state.get("technical_spec")),
            json_block("Functional Specification", state.get("functional_spec")),
            json_block("Future-State Design Brief", state.get("future_state_brief")),
            json_block("Architecture Diagrams", state.get("diagrams_mermaid")),
        ],
    )
    response = invoke_llm(
        prompt,
        trace_context=state.get("trace_context"),
        model=config.model,
        reasoning_effort=config.reasoning_effort,
        temperature=config.temperature,
    )
    build_spec = parse_json_object_response(str(response), "Build spec")
    build_spec.setdefault("build_spec_version", "1.0")
    return build_spec


def _merge_llm_build_spec(
    seed_build_spec: dict[str, Any],
    llm_build_spec: dict[str, Any],
) -> dict[str, Any]:
    """Preserve identity-critical seed fields while accepting safe LLM enrichments."""
    merged = dict(seed_build_spec)
    if isinstance(llm_build_spec.get("target_platform"), str):
        merged["target_platform"] = llm_build_spec["target_platform"]
    if isinstance(llm_build_spec.get("dependencies"), list):
        merged["dependencies"] = llm_build_spec["dependencies"]
    if isinstance(llm_build_spec.get("validation_plan"), dict):
        validation_plan = dict(seed_build_spec.get("validation_plan", {}))
        for key, value in llm_build_spec["validation_plan"].items():
            if isinstance(value, list):
                validation_plan[key] = [str(item) for item in value]
        merged["validation_plan"] = validation_plan

    llm_units = {
        str(unit.get("unit_id")): unit
        for unit in _as_list(llm_build_spec.get("implementation_units"))
        if isinstance(unit, dict) and unit.get("unit_id")
    }
    merged_units: list[dict[str, Any]] = []
    identity_fields = {
        "unit_id",
        "pipeline_id",
        "phase",
        "source_jobs",
        "source_files",
        "transformation_step_ids",
        "business_rule_ids",
        "schema_refs",
    }
    list_fields = {
        "target_components",
        "target_services",
        "expected_artifact_types",
        "implementation_prerequisites",
        "hitl_prerequisites",
        "acceptance_criteria",
        "validation_checks",
        "inputs",
        "outputs",
    }
    for seed_unit in seed_build_spec.get("implementation_units", []):
        if not isinstance(seed_unit, dict):
            continue
        unit = dict(seed_unit)
        llm_unit = llm_units.get(str(seed_unit.get("unit_id")), {})
        if isinstance(llm_unit, dict):
            if str(llm_unit.get("description") or "").strip():
                unit["description"] = str(llm_unit["description"]).strip()
            for key in list_fields:
                value = llm_unit.get(key)
                if isinstance(value, list):
                    unit[key] = [str(item) for item in value]

        for key in identity_fields:
            unit[key] = seed_unit[key]
        merged_units.append(unit)
    merged["implementation_units"] = merged_units

    source_refs = dict(seed_build_spec.get("source_refs", {}))
    if isinstance(llm_build_spec.get("source_refs"), dict):
        for key, value in llm_build_spec["source_refs"].items():
            if value and key not in source_refs:
                source_refs[key] = value
    merged["source_refs"] = source_refs
    return merged


def generate_build_spec(state: Agent4State) -> Agent4State:
    """Generate and persist the Agent 5 handoff build specification."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "generate_build_spec"}
    with log_context(run_id=run_id, node="generate_build_spec"):
        logger.info("Starting generate_build_spec node.", extra=log_extra)
        if state.get("hitl_decision") != "approved":
            raise ValueError("Build spec generation requires approved HITL decision.")

        seed_build_spec = _deterministic_build_spec(state)
        if state.get("enable_llm_generation") is False:
            build_spec = seed_build_spec
            llm_used = False
        else:
            build_spec = _merge_llm_build_spec(
                seed_build_spec,
                _llm_build_spec(state, seed_build_spec),
            )
            llm_used = True
        validate_build_spec(build_spec, state.get("blueprint"), state.get("manifest"))

        build_spec_path = Path(state["artifact_dir"]) / "build_spec_draft.json"
        write_artifact(build_spec_path, build_spec)
        logger.info(
            "Completed generate_build_spec node with %s units.",
            len(build_spec.get("implementation_units", [])),
            extra=log_extra,
        )
        return {
            "build_spec": build_spec,
            "build_spec_path": str(build_spec_path),
            "build_spec_llm_used": llm_used,
            "llm_task_configs": record_llm_task_config(state, "build_spec"),
        }
