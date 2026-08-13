"""Orchestrator adapter for Agent 4."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.graph import build_graph
from app.Agents.architecture_agent.nodes.generate_build_spec import generate_build_spec
from app.Agents.architecture_agent.nodes.load_inputs import load_inputs
from app.Agents.architecture_agent.nodes.persist_final_artifacts import (
    persist_final_artifacts,
)
from app.Agents.architecture_agent.state import (
    build_initial_agent4_state,
    derive_artifact_dir,
)
from app.Agents.architecture_agent.tools.fs_tools import read_artifact
from app.Agents.architecture_agent.tools.checkpointing import (
    default_checkpoint_path,
    open_sqlite_checkpointer,
)
from app.Agents.orchestrator.config import GateID
from app.Agents.orchestrator.errors import AgentReviewPending
from app.mmis_global_state import (
    AgentName,
    GateRecord,
    GateStatus,
    MacroReviewPhase,
    MMISGlobalState,
)


_OWNED_REF_FIELDS = (
    "adrs_ref",
    "architecture_diagram_ref",
    "diagram_ref",
    "migration_plan_ref",
    "build_spec_ref",
    "final_artifacts_ref",
)
_ALLOWED_REVIEW_SECTIONS = (
    "phased_plan",
    "env_topology",
    "implementation_readiness",
    "diagrams",
    "safety",
)
_SECTION_ALIASES = {
    "phased_topology": "phased_plan",
    "phased_migration": "phased_plan",
    "phased_migration_plan": "phased_plan",
    "migration_phases": "phased_plan",
    "phase_plan": "phased_plan",
    "environment_topology": "env_topology",
    "env_topology_fragment": "env_topology",
    "environment_topology_fragment": "env_topology",
    "topology": "env_topology",
    "readiness": "implementation_readiness",
    "implementation_readiness_fragment": "implementation_readiness",
    "diagram": "diagrams",
    "architecture_diagram": "diagrams",
    "diagrams_fragment": "diagrams",
    "safety_fragment": "safety",
    "rollback": "safety",
    "validation": "safety",
}


def run(state: MMISGlobalState) -> MMISGlobalState:
    """Run Agent 4 and return state with only Agent 4-owned refs updated."""

    _validate_required_inputs(state)
    original = state.model_copy(deep=True)
    agent_state = build_initial_agent4_state(_agent4_workspace_view(state))
    if _starts_new_agent4_version(state):
        agent_state["artifact_dir"] = derive_artifact_dir(
            state.run_id,
            str(_workspace_root(state)),
            create_new_version=True,
        )
    agent_state["technical_spec_ref"] = _json_ref(state.technical_spec_ref)
    agent_state["functional_spec_ref"] = _json_ref(state.functional_spec_ref)
    agent_state["tech_function_spec_ref"] = _json_ref(state.tech_function_spec_ref)
    agent_state["enable_llm_generation"] = _agent4_llm_enabled()
    agent_state["hitl_mode"] = "interrupt_payload"

    resume_payload = _agent4_resume_payload(state)
    if resume_payload is not None:
        agent_state["hitl_resume_payload"] = resume_payload

    if resume_payload and resume_payload.get("decision") == "approved":
        final_state = _finalize_approved_draft(state, agent_state, resume_payload)
        output_paths = _require_output_paths(final_state)
        updated = original.model_copy(deep=True)
        for field_name in _OWNED_REF_FIELDS:
            setattr(updated, field_name, output_paths[field_name])
        return updated

    workspace_root = _workspace_root(state)
    checkpoint_path = default_checkpoint_path(state.run_id, str(workspace_root))
    config = {
        "recursion_limit": 60,
        "configurable": {
            "thread_id": state.thread_id or f"agent_4::{state.run_id}",
        },
    }

    with open_sqlite_checkpointer(checkpoint_path) as checkpointer:
        if resume_payload is None:
            graph = build_graph(
                state.run_id,
                checkpointer=checkpointer,
                interrupt_before=["hitl_review"],
            )
            final_state = graph.invoke(agent_state, config)
        else:
            graph = build_graph(
                state.run_id,
                checkpointer=checkpointer,
                interrupt_before=["update_global_state"],
            )
            resume_update = {
                "hitl_mode": "interrupt_payload",
                "hitl_resume_payload": resume_payload,
            }
            if resume_payload.get("decision") == "rejected" and _starts_new_agent4_version(state):
                resume_update["artifact_dir"] = agent_state["artifact_dir"]
                resume_update["max_critique_iterations"] = 0
                resume_update["critique_rejection_count"] = 0
            graph.update_state(
                config,
                resume_update,
            )
            final_state = graph.invoke(None, config)
            if resume_payload.get("decision") == "approved" and _is_review_pending(final_state):
                final_state = _run_approved_fallback(
                    state,
                    agent_state,
                    resume_payload,
                )

    if _is_review_pending(final_state):
        raise AgentReviewPending(
            agent_name="architecture_agent",
            gate_id=GateID.AGENT_4_REVIEW.value,
            review_phase="ARCHITECTURE",
            draft_plan_path=final_state.get("draft_plan_path"),
            draft_review_manifest_path=final_state.get("draft_review_manifest_path"),
            allowed_sections=list(_ALLOWED_REVIEW_SECTIONS),
            checkpoint_path=str(checkpoint_path),
            message="Agent 4 draft architecture package is ready for internal review.",
        )

    output_paths = _require_output_paths(final_state)
    updated = original.model_copy(deep=True)
    for field_name in _OWNED_REF_FIELDS:
        setattr(updated, field_name, output_paths[field_name])

    return updated




def _agent4_llm_enabled() -> bool:
    value = os.getenv("AGENT4_ENABLE_LLM_GENERATION")
    if value is None:
        return True
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}



def _finalize_approved_draft(
    state: MMISGlobalState,
    agent_state: dict[str, Any],
    resume_payload: dict[str, Any],
) -> dict[str, Any]:
    """Create final Agent 4 refs from the latest human-approved draft package."""

    loaded_state = dict(agent_state)
    loaded_state.update(load_inputs(loaded_state))
    artifact_dir = Path(str(loaded_state["artifact_dir"]))
    legacy_docs_dir = Path(state.workspace_path) / "output" / "docs"
    review_manifest_path = _first_existing_path(
        artifact_dir / "review_manifest.json",
        legacy_docs_dir / "review_manifest.json",
    )
    review_manifest = read_artifact(review_manifest_path)
    source_artifacts = (
        review_manifest.get("source_artifacts", {})
        if isinstance(review_manifest, dict)
        else {}
    )

    draft_plan_path = Path(
        str(review_manifest.get("draft_plan_path") or artifact_dir / "migration_plan_draft.md")
    )
    blueprint_path = Path(
        str(source_artifacts.get("blueprint_path") or artifact_dir / "migration_blueprint.json")
    )
    phased_plan_path = Path(
        str(source_artifacts.get("phased_plan_fragment_path") or artifact_dir / "phased_plan_fragment.md")
    )
    env_topology_path = Path(
        str(source_artifacts.get("env_topology_fragment_path") or artifact_dir / "env_topology_fragment.md")
    )
    readiness_path = Path(
        str(
            source_artifacts.get("implementation_readiness_fragment_path")
            or artifact_dir / "implementation_readiness_fragment.md"
        )
    )
    diagrams_path = Path(
        str(source_artifacts.get("diagrams_fragment_path") or artifact_dir / "diagrams_fragment.json")
    )
    safety_path = Path(
        str(source_artifacts.get("safety_fragment_path") or artifact_dir / "safety_fragment.md")
    )
    reasoning_path = _first_existing_path(
        artifact_dir / "architecture_reasoning.md",
        legacy_docs_dir / "architecture_reasoning.md",
        required=False,
    )

    final_state = dict(loaded_state)
    final_state.update(
        {
            "blueprint": read_artifact(blueprint_path),
            "blueprint_path": str(blueprint_path),
            "phased_plan_body_md": read_artifact(phased_plan_path),
            "phased_plan_fragment_path": str(phased_plan_path),
            "env_topology_md": read_artifact(env_topology_path),
            "env_topology_fragment_path": str(env_topology_path),
            "implementation_readiness_md": read_artifact(readiness_path),
            "implementation_readiness_fragment_path": str(readiness_path),
            "diagrams_mermaid": read_artifact(diagrams_path),
            "diagrams_fragment_path": str(diagrams_path),
            "safety_md": read_artifact(safety_path),
            "safety_fragment_path": str(safety_path),
            "architecture_reasoning_md": (
                read_artifact(reasoning_path) if reasoning_path else ""
            ),
            "architecture_reasoning_path": str(reasoning_path) if reasoning_path else None,
            "migration_plan_md": read_artifact(draft_plan_path),
            "draft_plan_path": str(draft_plan_path),
            "draft_review_manifest_path": str(review_manifest_path),
            "hitl_decision": "approved",
            "hitl_reviewer": resume_payload.get("reviewer") or "orchestrator",
            "hitl_comments": resume_payload.get("comments"),
            "hitl_affected_sections": None,
            "hitl_resume_payload": resume_payload,
            "global_state": state.model_dump(mode="json"),
        }
    )
    final_state.update(generate_build_spec(final_state))
    final_state.update(persist_final_artifacts(final_state))
    return final_state


def _first_existing_path(
    *candidates: Path,
    required: bool = True,
) -> Path | None:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    if required:
        raise FileNotFoundError(
            "None of the expected Agent 4 artifact paths exist: "
            + ", ".join(str(candidate) for candidate in candidates)
        )
    return None
def _run_approved_fallback(
    state: MMISGlobalState,
    agent_state: dict[str, Any],
    resume_payload: dict[str, Any],
) -> dict[str, Any]:
    """Finalize after a regenerated draft paused without an interrupt checkpoint."""

    fallback_state = dict(agent_state)
    fallback_state["hitl_mode"] = "interrupt_payload"
    fallback_state["hitl_resume_payload"] = resume_payload
    fallback_state.pop("hitl_interrupt_payload", None)
    fallback_config = {
        "recursion_limit": 60,
        "configurable": {
            "thread_id": f"{state.thread_id or f'agent_4::{state.run_id}'}::approved_fallback",
        },
    }
    fallback_graph = build_graph(state.run_id)
    return fallback_graph.invoke(fallback_state, fallback_config)
def _validate_required_inputs(state: MMISGlobalState) -> None:
    missing = [
        field_name
        for field_name in (
            "analysis_report_ref",
            "future_state_brief_ref",
        )
        if not getattr(state, field_name)
    ]
    if not (
        state.tech_function_spec_ref
        or (state.technical_spec_ref and state.functional_spec_ref)
    ):
        missing.append("technical_spec_ref+functional_spec_ref or tech_function_spec_ref")
    if missing:
        raise ValueError(f"Missing required Agent 4 input refs: {', '.join(missing)}")


def _starts_new_agent4_version(state: MMISGlobalState) -> bool:
    """Architecture rework/reject starts the next Agent 4 artifact version."""

    for gate_id in (
        GateID.AGENT_4_REVIEW.value,
        GateID.MACRO_REVIEW_GATEWAY.value,
    ):
        gate = state.gates.get(gate_id)
        if gate is None:
            continue
        gate = GateRecord.model_validate(gate)
        if (
            gate.status == GateStatus.REWORK_REQUESTED
            and gate.target_agent == AgentName.AGENT_4
            and gate.review_phase == MacroReviewPhase.ARCHITECTURE
        ):
            return True
    return False


def _agent4_workspace_view(state: MMISGlobalState) -> MMISGlobalState:
    """Return a copy whose workspace_path matches Agent 4's root expectation."""

    workspace_root = _workspace_root(state)
    return state.model_copy(update={"workspace_path": str(workspace_root)}, deep=True)


def _workspace_root(state: MMISGlobalState) -> Path:
    workspace_path = Path(state.workspace_path)
    if workspace_path.name == state.run_id:
        return workspace_path.parent
    return workspace_path


def _json_ref(ref: str | None) -> str | None:
    if not ref:
        return None
    path = Path(ref)
    if path.suffix.lower() == ".json":
        return ref
    json_path = path.with_suffix(".json")
    if json_path.is_file():
        return str(json_path)
    return ref


def _agent4_resume_payload(state: MMISGlobalState) -> dict[str, Any] | None:
    gate = state.gates.get(GateID.AGENT_4_REVIEW.value)
    if gate is None:
        return None
    gate = GateRecord.model_validate(gate)
    if gate.status == GateStatus.PASSED:
        return {
            "decision": "approved",
            "reviewer": gate.reviewer or "orchestrator",
            "comments": gate.notes,
            "affected_sections": None,
            "section_feedback": {},
        }
    if gate.status == GateStatus.REWORK_REQUESTED and gate.target_agent == AgentName.AGENT_4:
        return {
            "decision": "rejected",
            "reviewer": gate.reviewer or "orchestrator",
            "comments": gate.notes or "Reviewer requested Agent 4 draft rework.",
            "affected_sections": _affected_sections_from_gate(gate),
            "section_feedback": _section_feedback_from_gate(gate),
        }
    return None


def _affected_sections_from_gate(gate: GateRecord) -> list[str]:
    affected: list[str] = []
    allowed = set(_ALLOWED_REVIEW_SECTIONS)
    for amendment in gate.amendments:
        for value in (amendment.get("section"), amendment.get("field_path")):
            section = _normalise_review_section(value)
            if section in allowed and section not in affected:
                affected.append(section)
    notes = (gate.notes or "").lower()
    for section in _ALLOWED_REVIEW_SECTIONS:
        if section.replace("_", " ") in notes and section not in affected:
            affected.append(section)
    return affected or list(_ALLOWED_REVIEW_SECTIONS)


def _section_feedback_from_gate(gate: GateRecord) -> dict[str, str]:
    feedback: dict[str, str] = {}
    for section in _affected_sections_from_gate(gate):
        feedback[section] = gate.notes or "Reviewer requested Agent 4 draft rework."
    return feedback


def _normalise_review_section(value: Any) -> str:
    normalised = (
        str(value or "")
        .strip()
        .lower()
        .replace("\\", "/")
        .replace("-", "_")
        .replace(" ", "_")
    )
    token = Path(normalised).stem
    return _SECTION_ALIASES.get(token, _SECTION_ALIASES.get(normalised, token))


def _is_review_pending(final_state: dict[str, Any]) -> bool:
    if final_state.get("hitl_interrupt_payload") and not final_state.get("hitl_decision"):
        return True
    output_paths = final_state.get("output_paths")
    missing_final_refs = not isinstance(output_paths, dict) or any(
        not output_paths.get(field_name) for field_name in _OWNED_REF_FIELDS
    )
    return bool(final_state.get("draft_plan_path")) and missing_final_refs


def _require_output_paths(final_state: dict[str, Any]) -> dict[str, str]:
    output_paths = final_state.get("output_paths")
    if not isinstance(output_paths, dict):
        raise ValueError("Agent 4 did not return output_paths.")

    missing = [
        field_name
        for field_name in _OWNED_REF_FIELDS
        if not output_paths.get(field_name)
    ]
    if missing:
        raise ValueError(
            "Agent 4 did not return required architecture refs: "
            + ", ".join(missing)
        )
    return {
        field_name: str(output_paths[field_name])
        for field_name in _OWNED_REF_FIELDS
    }
