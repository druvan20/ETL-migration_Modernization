"""Lightweight validators for Agent 4 structured artifacts."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger

logger = get_logger(__name__)

PHASE_KEYS = ("P1", "P2", "P3", "P4")
BLUEPRINT_REQUIRED_KEYS = ("blueprint_version", "phases", "job_phase_assignments")
BUILD_SPEC_REQUIRED_KEYS = (
    "build_spec_version",
    "target_platform",
    "implementation_units",
    "dependencies",
    "validation_plan",
)


def _require_mapping(obj: Any, artifact_name: str) -> Mapping[str, Any]:
    if not isinstance(obj, Mapping):
        raise ValueError(f"{artifact_name} must be a JSON object.")
    return obj


def _missing_keys(obj: Mapping[str, Any], required_keys: Iterable[str]) -> list[str]:
    return [key for key in required_keys if key not in obj]


def _require_top_level_keys(
    obj: Mapping[str, Any],
    required_keys: Iterable[str],
    artifact_name: str,
) -> None:
    missing = _missing_keys(obj, required_keys)
    if missing:
        raise ValueError(
            f"{artifact_name} is missing required top-level keys: "
            f"{', '.join(missing)}."
        )


def _validate_phase_keys(phases: Any, artifact_name: str) -> None:
    if not isinstance(phases, Mapping):
        raise ValueError(f"{artifact_name}.phases must be a JSON object.")

    actual_keys = tuple(phases.keys())
    if actual_keys != PHASE_KEYS:
        raise ValueError(
            f"{artifact_name}.phases must contain exactly these keys in order: "
            f"{', '.join(PHASE_KEYS)}. Found: {', '.join(actual_keys) or 'none'}."
        )

    for phase_key, phase_value in phases.items():
        if not isinstance(phase_value, Mapping):
            raise ValueError(f"{artifact_name}.phases.{phase_key} must be an object.")
        if not phase_value.get("name"):
            raise ValueError(f"{artifact_name}.phases.{phase_key}.name is required.")


def _assignment_phase(assignment: Any, index: int) -> str:
    if not isinstance(assignment, Mapping):
        raise ValueError(f"Blueprint job assignment at index {index} must be an object.")

    phase = assignment.get("phase")
    if phase not in PHASE_KEYS:
        raise ValueError(
            f"Blueprint job assignment at index {index} has invalid phase "
            f"'{phase}'. Expected one of: {', '.join(PHASE_KEYS)}."
        )

    if not assignment.get("pipeline_id"):
        raise ValueError(f"Blueprint job assignment at index {index} needs pipeline_id.")
    if not assignment.get("job_id"):
        raise ValueError(f"Blueprint job assignment at index {index} needs job_id.")
    if str(assignment.get("job_id", "")).startswith("manifest_job_ordinal"):
        raise ValueError(
            f"Blueprint job assignment at index {index} uses placeholder job_id "
            f"{assignment.get('job_id')}."
        )
    if not str(assignment.get("rationale", "")).strip():
        raise ValueError(f"Blueprint job assignment at index {index} needs rationale.")

    return phase


def validate_blueprint(obj: Any) -> Mapping[str, Any]:
    """Validate a migration blueprint and return it unchanged on success."""
    logger.debug("Validating migration blueprint.")
    blueprint = _require_mapping(obj, "Blueprint")
    _require_top_level_keys(blueprint, BLUEPRINT_REQUIRED_KEYS, "Blueprint")
    _validate_phase_keys(blueprint["phases"], "Blueprint")

    assignments = blueprint["job_phase_assignments"]
    if not isinstance(assignments, list):
        raise ValueError("Blueprint.job_phase_assignments must be a list.")
    if not assignments:
        raise ValueError("Blueprint.job_phase_assignments must not be empty.")

    seen_job_keys: set[tuple[str, str]] = set()
    for index, assignment in enumerate(assignments):
        _assignment_phase(assignment, index)
        job_key = (assignment["pipeline_id"], assignment["job_id"])
        if job_key in seen_job_keys:
            raise ValueError(
                "Blueprint assigns the same pipeline/job more than once: "
                f"{assignment['pipeline_id']}/{assignment['job_id']}."
            )
        seen_job_keys.add(job_key)

    logger.info(
        "Validated migration blueprint with %s job assignments.",
        len(assignments),
    )
    return blueprint


def _manifest_job_keys(manifest: Mapping[str, Any]) -> set[tuple[str, str]]:
    pipelines = manifest.get("pipelines")
    if not isinstance(pipelines, list):
        raise ValueError("Manifest.pipelines must be a list.")
    job_keys: set[tuple[str, str]] = set()
    for pipeline_index, pipeline in enumerate(pipelines):
        if not isinstance(pipeline, Mapping):
            raise ValueError(f"Manifest pipeline at index {pipeline_index} must be an object.")
        pipeline_id = pipeline.get("pipeline_id")
        if not pipeline_id:
            raise ValueError(f"Manifest pipeline at index {pipeline_index} needs pipeline_id.")
        jobs = pipeline.get("jobs")
        if not isinstance(jobs, list):
            raise ValueError(f"Manifest pipeline {pipeline_id}.jobs must be a list.")
        for job_index, job in enumerate(jobs):
            if not isinstance(job, Mapping):
                raise ValueError(
                    f"Manifest pipeline {pipeline_id} job at index {job_index} must be an object."
                )
            job_id = job.get("job_id")
            if not job_id:
                raise ValueError(
                    f"Manifest pipeline {pipeline_id} job at index {job_index} needs job_id."
                )
            job_keys.add((str(pipeline_id), str(job_id)))
    return job_keys


def validate_blueprint_against_manifest(
    blueprint_obj: Any,
    manifest_obj: Any,
) -> Mapping[str, Any]:
    """Validate exact manifest job coverage for a migration blueprint."""
    blueprint = validate_blueprint(blueprint_obj)
    manifest = _require_mapping(manifest_obj, "Manifest")
    manifest_keys = _manifest_job_keys(manifest)
    assignment_keys = {
        (str(assignment["pipeline_id"]), str(assignment["job_id"]))
        for assignment in blueprint["job_phase_assignments"]
    }
    missing = sorted(manifest_keys - assignment_keys)
    extra = sorted(assignment_keys - manifest_keys)
    if missing:
        sample = ", ".join(f"{pipeline_id}/{job_id}" for pipeline_id, job_id in missing[:10])
        raise ValueError(f"Blueprint is missing manifest jobs: {sample}.")
    if extra:
        sample = ", ".join(f"{pipeline_id}/{job_id}" for pipeline_id, job_id in extra[:10])
        raise ValueError(f"Blueprint assigns jobs not present in manifest: {sample}.")

    if manifest_keys and any(job_id.startswith("manifest_job_ordinal") for _, job_id in assignment_keys):
        raise ValueError("Blueprint uses ordinal placeholder job IDs while manifest has real job IDs.")
    return blueprint


BUILD_UNIT_REQUIRED_KEYS = (
    "unit_id",
    "pipeline_id",
    "source_jobs",
    "source_files",
    "transformation_step_ids",
    "business_rule_ids",
    "schema_refs",
    "target_components",
    "target_services",
    "expected_artifact_types",
    "implementation_prerequisites",
    "hitl_prerequisites",
    "acceptance_criteria",
    "validation_checks",
)


def validate_build_spec(
    obj: Any,
    blueprint_obj: Any | None = None,
    manifest_obj: Any | None = None,
) -> Mapping[str, Any]:
    """Validate an Agent 5 handoff build spec and return it unchanged on success."""
    logger.debug("Validating Agent 5 build spec.")
    build_spec = _require_mapping(obj, "Build spec")
    _require_top_level_keys(build_spec, BUILD_SPEC_REQUIRED_KEYS, "Build spec")

    implementation_units = build_spec["implementation_units"]
    if not isinstance(implementation_units, list):
        raise ValueError("Build spec.implementation_units must be a list.")
    if not implementation_units:
        raise ValueError("Build spec.implementation_units must not be empty.")

    for index, unit in enumerate(implementation_units):
        if not isinstance(unit, Mapping):
            raise ValueError(
                f"Build spec implementation unit at index {index} must be an object."
            )
        missing = _missing_keys(unit, BUILD_UNIT_REQUIRED_KEYS)
        if missing:
            raise ValueError(
                f"Build spec implementation unit at index {index} is missing keys: "
                f"{', '.join(missing)}."
            )
        if not unit.get("unit_id"):
            raise ValueError(
                f"Build spec implementation unit at index {index} needs unit_id."
            )
        if not unit.get("pipeline_id"):
            raise ValueError(
                f"Build spec implementation unit at index {index} needs pipeline_id."
            )
        if not isinstance(unit.get("source_jobs"), list) or not unit["source_jobs"]:
            raise ValueError(
                f"Build spec implementation unit {unit.get('unit_id')} needs non-empty source_jobs."
            )
        for list_key in (
            "source_files",
            "transformation_step_ids",
            "business_rule_ids",
            "schema_refs",
            "target_components",
            "target_services",
            "expected_artifact_types",
            "implementation_prerequisites",
            "hitl_prerequisites",
            "acceptance_criteria",
            "validation_checks",
        ):
            if not isinstance(unit.get(list_key), list):
                raise ValueError(
                    f"Build spec implementation unit {unit.get('unit_id')}.{list_key} must be a list."
                )

    if blueprint_obj is not None:
        blueprint = validate_blueprint(blueprint_obj)
        blueprint_keys = {
            (str(item["pipeline_id"]), str(item["job_id"]))
            for item in blueprint["job_phase_assignments"]
        }
        for unit in implementation_units:
            for source_job in unit["source_jobs"]:
                key = (str(unit["pipeline_id"]), str(source_job))
                if key not in blueprint_keys:
                    raise ValueError(
                        "Build spec implementation unit "
                        f"{unit.get('unit_id')} references source job not assigned in blueprint: "
                        f"{key[0]}/{key[1]}."
                    )

    if manifest_obj is not None:
        manifest_keys = _manifest_job_keys(_require_mapping(manifest_obj, "Manifest"))
        for unit in implementation_units:
            for source_job in unit["source_jobs"]:
                key = (str(unit["pipeline_id"]), str(source_job))
                if key not in manifest_keys:
                    raise ValueError(
                        "Build spec implementation unit "
                        f"{unit.get('unit_id')} references source job not present in manifest: "
                        f"{key[0]}/{key[1]}."
                    )

    if not isinstance(build_spec["dependencies"], list):
        raise ValueError("Build spec.dependencies must be a list.")
    if not isinstance(build_spec["validation_plan"], Mapping):
        raise ValueError("Build spec.validation_plan must be an object.")
    if not build_spec["validation_plan"].get("reconciliation_checks"):
        raise ValueError("Build spec.validation_plan.reconciliation_checks is required.")
    source_refs = build_spec.get("source_refs")
    if not isinstance(source_refs, Mapping):
        raise ValueError("Build spec.source_refs must be an object.")
    for key in (
        "migration_plan_ref",
        "technical_spec_ref",
        "functional_spec_ref",
        "future_state_brief_ref",
        "blueprint_ref",
    ):
        if key not in source_refs:
            raise ValueError(f"Build spec.source_refs.{key} is required.")

    logger.info(
        "Validated Agent 5 build spec with %s implementation units.",
        len(implementation_units),
    )
    return build_spec
