"""Internal state contract for the Architecture Agent."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

from app.mmis_global_state import MMISGlobalState


ReviewSection = Literal[
    "phased_plan",
    "env_topology",
    "implementation_readiness",
    "diagrams",
    "safety",
]
HITLDecision = Literal["approved", "rejected"]
CritiqueDecision = Literal["approved", "rejected"]
FinalOutputKey = Literal[
    "adrs_ref",
    "migration_plan_ref",
    "build_spec_ref",
    "architecture_diagram_ref",
    "diagram_ref",
    "final_artifacts_ref",
]


class FinalOutputPaths(TypedDict, total=False):
    """Final approved artifact refs that map to MMISGlobalState fields."""

    adrs_ref: str
    migration_plan_ref: str
    build_spec_ref: str
    architecture_diagram_ref: str
    diagram_ref: str
    final_artifacts_ref: str


class Agent4State(TypedDict, total=False):
    """LangGraph working state for Agent 4.

    Large artifacts are represented as file references where possible. Draft
    review paths are intentionally separate from final output refs.
    """

    # Global state snapshot and copied orchestration inputs.
    global_state: MMISGlobalState | dict[str, Any]
    run_id: str
    thread_id: NotRequired[str | None]
    workspace_path: NotRequired[str | None]
    artifact_dir: str
    target_config: dict[str, Any]
    trace_context: dict[str, Any]
    manifest_ref: NotRequired[str | None]
    analysis_report_ref: NotRequired[str | None]
    technical_spec_ref: NotRequired[str | None]
    functional_spec_ref: NotRequired[str | None]
    tech_function_spec_ref: NotRequired[str | None]
    future_state_brief_ref: NotRequired[str | None]
    human_reviewer_pool: list[dict[str, Any]]

    # Loaded upstream artifacts.
    manifest: dict[str, Any]
    analysis_report: dict[str, Any]
    technical_spec: Any
    functional_spec: Any
    tech_function_spec: NotRequired[Any | None]
    future_state_brief: Any
    canonical_inputs: dict[str, Any]
    canonical_inputs_path: str

    # Generated artifacts and fragments.
    blueprint: dict[str, Any]
    blueprint_path: str
    phased_plan_body_md: str
    phased_plan_fragment_path: str
    env_topology_md: str
    env_topology_fragment_path: str
    implementation_readiness_md: str
    implementation_readiness_fragment_path: str
    diagrams_mermaid: dict[str, str]
    diagrams_fragment_path: str
    safety_md: str
    safety_fragment_path: str
    architecture_reasoning_md: str
    architecture_reasoning_path: str
    llm_used: bool
    llm_model: str
    llm_reasoning_effort: str
    llm_task_configs: dict[str, dict[str, Any]]
    enable_llm_generation: bool
    migration_plan_md: str
    build_spec: dict[str, Any]
    build_spec_path: str

    # HITL review state.
    gate_id: str
    draft_plan_path: str
    draft_review_manifest_path: str
    critique_decision: NotRequired[CritiqueDecision | None]
    critique_comments: NotRequired[str | None]
    critique_affected_sections: NotRequired[list[ReviewSection] | None]
    critique_iteration: int
    critique_rejection_count: int
    max_critique_iterations: int
    critique_history: list[dict[str, Any]]
    hitl_decision: NotRequired[HITLDecision | None]
    hitl_mode: NotRequired[Literal["local_cli", "interrupt_payload"]]
    hitl_interrupt_payload: NotRequired[dict[str, Any] | None]
    hitl_resume_payload: NotRequired[dict[str, Any] | None]
    hitl_reviewer: NotRequired[str | None]
    hitl_comments: NotRequired[str | None]
    hitl_affected_sections: NotRequired[list[ReviewSection] | None]
    section_feedback: dict[ReviewSection, str]
    sections_to_regenerate: list[ReviewSection]
    review_iteration: int
    max_review_iterations: int
    review_history: list[dict[str, Any]]

    # Final approved refs only.
    output_paths: FinalOutputPaths
    adrs_path: str
    architecture_diagram_path: str
    diagrams_path: str
    final_artifacts_manifest_path: str


def derive_artifact_dir(
    run_id: str,
    workspace_path: str | None = None,
    *,
    create_new_version: bool = False,
) -> str:
    """Return Agent 4's versioned artifact directory for a run."""
    root = Path(workspace_path) if workspace_path else Path("workspace")
    base_dir = root / run_id / "output" / "docs" / "architecture_agent" / "artifacts" / run_id
    version = _next_version(base_dir) if create_new_version else _latest_version(base_dir)
    return str(base_dir / f"v{version}")


def _latest_version(base_dir: Path) -> int:
    versions = _existing_versions(base_dir)
    return max(versions) if versions else 1


def _next_version(base_dir: Path) -> int:
    versions = _existing_versions(base_dir)
    if not versions:
        return 1
    return max(versions) + 1


def _existing_versions(base_dir: Path) -> list[int]:
    if not base_dir.exists():
        return []
    versions: list[int] = []
    for child in base_dir.iterdir():
        if child.is_dir() and child.name.startswith("v"):
            suffix = child.name[1:]
            if suffix.isdigit():
                versions.append(int(suffix))
    return versions


def build_initial_agent4_state(global_state: MMISGlobalState) -> Agent4State:
    """Create the initial Agent 4 state from orchestrator global state."""
    run_id = global_state.run_id

    return {
        "global_state": global_state.model_dump(mode="json"),
        "run_id": run_id,
        "thread_id": global_state.thread_id,
        "workspace_path": global_state.workspace_path,
        "artifact_dir": derive_artifact_dir(run_id, global_state.workspace_path),
        "target_config": dict(global_state.target_config),
        "trace_context": dict(global_state.trace_context),
        "manifest_ref": global_state.manifest_ref,
        "analysis_report_ref": global_state.analysis_report_ref,
        "technical_spec_ref": global_state.technical_spec_ref,
        "functional_spec_ref": global_state.functional_spec_ref,
        "tech_function_spec_ref": global_state.tech_function_spec_ref,
        "future_state_brief_ref": global_state.future_state_brief_ref,
        "human_reviewer_pool": list(global_state.human_reviewer_pool),
        "gate_id": f"agent_4_review::{run_id}",
        "section_feedback": {},
        "sections_to_regenerate": [],
        "review_iteration": 0,
        "max_review_iterations": 3,
        "review_history": [],
        "critique_iteration": 0,
        "critique_rejection_count": 0,
        "max_critique_iterations": 2,
        "critique_history": [],
        "output_paths": {},
        "hitl_mode": "local_cli",
    }
