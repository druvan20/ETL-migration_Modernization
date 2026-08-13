from __future__ import annotations

from pathlib import Path

from app.Agents.business_analysis_agent.graph.workflow import (
    BusinessAnalysisExecutionError,
    run_business_analysis_state,
)
from app.Agents.business_analysis_agent.schemas.loaders import (
    InputLoadError,
    load_agent_input_bundle,
)
from app.Agents.business_analysis_agent.settings import load_ba_settings
from app.mmis_global_state import MMISGlobalState


def run(state: MMISGlobalState) -> MMISGlobalState:
    """Run Agent 3 from the global orchestrator state contract."""

    _require_ref(state.analysis_report_ref, "analysis_report_ref")
    _require_ref(state.technical_spec_ref, "technical_spec_ref")
    _require_ref(state.functional_spec_ref, "functional_spec_ref")
    _require_workspace(state.workspace_path)

    output_dir = _next_output_dir(state)
    settings = load_ba_settings()
    result = run_business_analysis_state(
        load_agent_input_bundle(
            state.analysis_report_ref,
            state.technical_spec_ref,
            state.functional_spec_ref,
            target_config=_agent_target_config(state),
        ),
        run_id=state.run_id,
        persist_artifacts=True,
        output_dir=output_dir,
        settings=settings,
        use_langgraph=True,
    )

    if result.get("errors"):
        messages = "; ".join(
            error.get("message", "unknown error")
            for error in result["errors"]
        )
        raise BusinessAnalysisExecutionError(messages)

    artifact_refs = result.get("artifact_refs") or {}
    json_ref = artifact_refs.get("json_ref")
    if not json_ref:
        raise BusinessAnalysisExecutionError(
            "Agent 3 completed without future-state brief JSON artifact"
        )

    return state.model_copy(update={"future_state_brief_ref": json_ref})


def _require_ref(value: str | None, field_name: str) -> None:
    if not value:
        raise InputLoadError(f"Agent 3 requires state.{field_name}")
    if not Path(value).is_file():
        raise InputLoadError(f"Agent 3 input ref does not exist: {value}")


def _require_workspace(value: str | None) -> None:
    if not value:
        raise InputLoadError("Agent 3 requires state.workspace_path")


def _agent_target_config(state: MMISGlobalState) -> dict:
    config = dict(state.target_config)
    if state.rework_instruction:
        config["rework_instruction"] = state.rework_instruction
    return config


def _next_output_dir(state: MMISGlobalState) -> Path:
    base_dir = (
        Path(state.workspace_path or "workspace")
        / "output"
        / "docs"
        / "business_analysis_agent"
        / "artifacts"
        / state.run_id
    )
    base_dir.mkdir(parents=True, exist_ok=True)
    existing_versions = [
        int(path.name[1:])
        for path in base_dir.glob("v*")
        if path.is_dir() and path.name[1:].isdigit()
    ]
    next_version = max(existing_versions, default=0) + 1
    output_dir = base_dir / f"v{next_version}"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir
