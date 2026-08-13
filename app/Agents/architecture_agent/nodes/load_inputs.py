"""Input loading node for Agent 4."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import (
    Agent4State,
    derive_artifact_dir,
)
from app.Agents.architecture_agent.tools.fs_tools import ensure_dir, read_artifact, write_artifact
from app.Agents.architecture_agent.tools.manifest_derivation import (
    derive_manifest_from_analysis,
)
from app.Agents.architecture_agent.tools.upstream_normalizer import (
    normalize_upstream_artifacts,
)
from app.mmis_global_state import MMISGlobalState

logger = get_logger(__name__)


def _required_ref(state: Agent4State, key: str) -> str:
    value = state.get(key)
    if not value:
        raise ValueError(f"Missing required Agent 4 input reference: {key}")
    return value


def _require_json_ref(path: str, key: str) -> None:
    if Path(path).suffix.lower() != ".json":
        raise ValueError(
            "Agent 4 input references must point to JSON artifacts. "
            f"{key} received non-JSON path: {path}"
        )


def _read_required(state: Agent4State, key: str) -> Any:
    path = _required_ref(state, key)
    _require_json_ref(path, key)
    logger.debug(
        "Reading required artifact ref %s from %s.",
        key,
        path,
        extra={"run_id": state.get("run_id", "-"), "node": "load_inputs"},
    )
    return read_artifact(path)


def _with_manifest_ref_in_global_state(
    state: Agent4State,
    manifest_ref: str,
) -> MMISGlobalState | dict[str, Any] | None:
    global_state = state.get("global_state")
    if isinstance(global_state, dict):
        updated = dict(global_state)
        updated["manifest_ref"] = manifest_ref
        return updated
    if isinstance(global_state, MMISGlobalState):
        updated_state = global_state.model_copy(deep=True)
        updated_state.manifest_ref = manifest_ref
        return updated_state
    return global_state


def _manifest_has_jobs(manifest: Any) -> bool:
    if not isinstance(manifest, dict):
        return False
    pipelines = manifest.get("pipelines")
    if not isinstance(pipelines, list) or not pipelines:
        return False
    return any(
        isinstance(pipeline, dict)
        and isinstance(pipeline.get("jobs"), list)
        and bool(pipeline["jobs"])
        for pipeline in pipelines
    )


def _load_or_create_manifest(
    state: Agent4State,
    analysis_report: dict[str, Any],
    artifact_dir: str,
) -> tuple[dict[str, Any], str, MMISGlobalState | dict[str, Any] | None]:
    manifest_ref = state.get("manifest_ref")
    if manifest_ref:
        _require_json_ref(manifest_ref, "manifest_ref")
        manifest_path = Path(manifest_ref)
        if manifest_path.exists():
            manifest = read_artifact(manifest_ref)
            if _manifest_has_jobs(manifest):
                return manifest, manifest_ref, state.get("global_state")
            logger.warning(
                "manifest_ref was provided but does not contain Agent 4 "
                "pipeline/job entries; deriving manifest from analysis_report_ref. "
                "Path: %s.",
                manifest_ref,
                extra={"run_id": state.get("run_id", "-"), "node": "load_inputs"},
            )
        else:
            logger.warning(
                "manifest_ref was provided but does not exist; deriving manifest from "
                "analysis_report_ref. Missing path: %s.",
                manifest_ref,
                extra={"run_id": state.get("run_id", "-"), "node": "load_inputs"},
            )

    analysis_report_ref = _required_ref(state, "analysis_report_ref")
    manifest = derive_manifest_from_analysis(analysis_report, analysis_report_ref)
    generated_manifest_ref = str(Path(artifact_dir) / "manifest.json")
    write_artifact(generated_manifest_ref, manifest)
    logger.info(
        "Derived manifest.json from analysis_report_ref and updated manifest_ref: %s.",
        generated_manifest_ref,
        extra={"run_id": state.get("run_id", "-"), "node": "load_inputs"},
    )
    return (
        manifest,
        generated_manifest_ref,
        _with_manifest_ref_in_global_state(state, generated_manifest_ref),
    )


def _load_agent2_specs(state: Agent4State) -> dict[str, Any]:
    technical_spec_ref = state.get("technical_spec_ref")
    functional_spec_ref = state.get("functional_spec_ref")
    combined_spec_ref = state.get("tech_function_spec_ref")

    if technical_spec_ref and functional_spec_ref:
        logger.info(
            "Using split Agent 2 technical and functional spec refs.",
            extra={"run_id": state.get("run_id", "-"), "node": "load_inputs"},
        )
        _require_json_ref(technical_spec_ref, "technical_spec_ref")
        _require_json_ref(functional_spec_ref, "functional_spec_ref")
        return {
            "technical_spec": read_artifact(technical_spec_ref),
            "functional_spec": read_artifact(functional_spec_ref),
            "tech_function_spec": None,
        }

    if technical_spec_ref or functional_spec_ref:
        missing_key = (
            "functional_spec_ref" if technical_spec_ref else "technical_spec_ref"
        )
        raise ValueError(
            "Agent 4 requires both split Agent 2 refs when either split ref is "
            f"provided. Missing: {missing_key}"
        )

    if combined_spec_ref:
        logger.info(
            "Using fallback combined Agent 2 spec ref.",
            extra={"run_id": state.get("run_id", "-"), "node": "load_inputs"},
        )
        _require_json_ref(combined_spec_ref, "tech_function_spec_ref")
        combined_spec = read_artifact(combined_spec_ref)
        return {
            "technical_spec": {},
            "functional_spec": {},
            "tech_function_spec": combined_spec,
        }

    raise ValueError(
        "Missing Agent 2 inputs: provide technical_spec_ref and "
        "functional_spec_ref, or fallback tech_function_spec_ref."
    )


def load_inputs(state: Agent4State) -> Agent4State:
    """Load upstream artifact references into Agent 4 working state."""
    run_id = _required_ref(state, "run_id")
    log_extra = {"run_id": run_id, "node": "load_inputs"}
    with log_context(run_id=run_id, node="load_inputs"):
        logger.info("Starting load_inputs node.", extra=log_extra)
        workspace_path = state.get("workspace_path")
        artifact_dir = state.get("artifact_dir") or derive_artifact_dir(run_id, workspace_path)
        ensure_dir(artifact_dir)
        logger.debug("Resolved artifact directory: %s.", artifact_dir, extra=log_extra)

        loaded_specs = _load_agent2_specs(state)
        analysis_report = _read_required(state, "analysis_report_ref")
        manifest, manifest_ref, updated_global_state = _load_or_create_manifest(
            state,
            analysis_report,
            artifact_dir,
        )
        future_state_brief = _read_required(state, "future_state_brief_ref")
        canonical_inputs = normalize_upstream_artifacts(
            analysis_report=analysis_report,
            technical_spec=loaded_specs["technical_spec"],
            functional_spec=loaded_specs["functional_spec"],
            future_state_brief=future_state_brief,
        )
        canonical_inputs_path = str(Path(artifact_dir) / "canonical_upstream_inputs.json")
        write_artifact(canonical_inputs_path, canonical_inputs)

        loaded_state: Agent4State = {
            "global_state": updated_global_state,
            "manifest_ref": manifest_ref,
            "manifest": manifest,
            "analysis_report": analysis_report,
            "future_state_brief": future_state_brief,
            "technical_spec": loaded_specs["technical_spec"],
            "functional_spec": loaded_specs["functional_spec"],
            "tech_function_spec": loaded_specs["tech_function_spec"],
            "canonical_inputs": canonical_inputs,
            "canonical_inputs_path": canonical_inputs_path,
            "target_config": dict(state.get("target_config", {})),
            "trace_context": dict(state.get("trace_context", {})),
            "artifact_dir": artifact_dir,
            "gate_id": state.get("gate_id") or f"agent_4_review::{run_id}",
            "section_feedback": dict(state.get("section_feedback", {})),
            "sections_to_regenerate": list(state.get("sections_to_regenerate", [])),
            "review_iteration": int(state.get("review_iteration", 0)),
            "max_review_iterations": int(state.get("max_review_iterations", 3)),
            "review_history": list(state.get("review_history", [])),
        }
        pipeline_count = len(loaded_state["manifest"].get("pipelines", []))
        logger.info(
            "Completed load_inputs node with %s manifest pipelines.",
            pipeline_count,
            extra=log_extra,
        )
        return loaded_state

