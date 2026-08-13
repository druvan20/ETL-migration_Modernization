"""Persist draft review artifacts for Agent 4."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.Agents.architecture_agent.tools.fs_tools import write_artifact
from app.mmis_global_state import AgentName, GateRecord, GateStatus, MMISGlobalState

logger = get_logger(__name__)


def _manifest_payload(
    state: Agent4State,
    draft_plan_path: Path,
    previous_draft_refs: list[str],
) -> dict[str, Any]:
    return {
        "artifact_type": "agent_4_review_manifest",
        "run_id": state["run_id"],
        "gate_id": state.get("gate_id"),
        "review_iteration": state.get("review_iteration", 0),
        "created_at": datetime.now(UTC).isoformat(),
        "draft_plan_path": str(draft_plan_path),
        "previous_draft_refs": previous_draft_refs,
        "draft_only": True,
        "status": "pending_review",
        "pre_hitl_critique": {
            "decision": state.get("critique_decision"),
            "iteration": state.get("critique_iteration", 0),
            "comments": state.get("critique_comments"),
            "history": state.get("critique_history", []),
        },
        "review_history": state.get("review_history", []),
        "review_sections": [
            "phased_plan",
            "env_topology",
            "implementation_readiness",
            "diagrams",
            "safety",
        ],
        "source_artifacts": {
            "blueprint_path": state.get("blueprint_path"),
            "phased_plan_fragment_path": state.get("phased_plan_fragment_path"),
            "env_topology_fragment_path": state.get("env_topology_fragment_path"),
            "implementation_readiness_fragment_path": state.get(
                "implementation_readiness_fragment_path"
            ),
            "diagrams_fragment_path": state.get("diagrams_fragment_path"),
            "safety_fragment_path": state.get("safety_fragment_path"),
        },
        "instructions": {
            "approved_decision": "approved",
            "rejected_decision": "rejected",
            "rejection_requires": [
                "comments",
                "affected_sections",
            ],
        },
    }


def _with_pending_gate(state: Agent4State) -> MMISGlobalState | dict[str, Any] | None:
    global_state = state.get("global_state")
    gate_id = state.get("gate_id") or f"agent_4_review::{state['run_id']}"
    created_at = datetime.now(UTC).isoformat()
    gate_payload = {
        "gate_id": gate_id,
        "status": GateStatus.PENDING.value,
        "reviewer": None,
        "decision": None,
        "feedback_impact": None,
        "target_agent": AgentName.AGENT_4.value,
        "notes": f"Review manifest: {state.get('draft_review_manifest_path') or 'pending'}",
        "created_at": created_at,
        "resolved_at": None,
    }
    if isinstance(global_state, dict):
        updated = dict(global_state)
        gates = dict(updated.get("gates") or {})
        gates[gate_id] = gate_payload
        updated["gates"] = gates
        return updated
    if isinstance(global_state, MMISGlobalState):
        updated_model = global_state.model_copy(deep=True)
        updated_model.gates[gate_id] = GateRecord(**gate_payload)
        return updated_model
    return global_state


def persist_review_package(state: Agent4State) -> Agent4State:
    """Persist draft migration plan and review manifest before HITL."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "persist_review_package"}
    with log_context(run_id=run_id, node="persist_review_package"):
        logger.info("Starting persist_review_package node.", extra=log_extra)
        migration_plan_md = state.get("migration_plan_md")
        if not migration_plan_md:
            raise ValueError("Cannot persist review package without migration_plan_md.")

        artifact_dir = Path(state["artifact_dir"])
        review_iteration = int(state.get("review_iteration", 0))
        draft_plan_path = artifact_dir / "migration_plan_draft.md"
        review_manifest_path = artifact_dir / "review_manifest.json"
        iter_draft_plan_path = artifact_dir / f"migration_plan_draft_iter_{review_iteration:02d}.md"
        iter_review_manifest_path = artifact_dir / f"review_manifest_iter_{review_iteration:02d}.json"
        previous_draft_refs = [
            str(item.get("draft_plan_path"))
            for item in state.get("review_history", [])
            if isinstance(item, dict) and item.get("draft_plan_path")
        ]

        manifest_payload = _manifest_payload(state, iter_draft_plan_path, previous_draft_refs)
        write_artifact(iter_draft_plan_path, migration_plan_md)
        write_artifact(iter_review_manifest_path, manifest_payload)
        write_artifact(draft_plan_path, migration_plan_md)
        write_artifact(review_manifest_path, {**manifest_payload, "draft_plan_path": str(draft_plan_path)})
        logger.info(
            "Completed persist_review_package node: %s, %s.",
            draft_plan_path,
            review_manifest_path,
            extra=log_extra,
        )
        return {
            "draft_plan_path": str(draft_plan_path),
            "draft_review_manifest_path": str(review_manifest_path),
            "draft_plan_iteration_path": str(iter_draft_plan_path),
            "draft_review_manifest_iteration_path": str(iter_review_manifest_path),
            "global_state": _with_pending_gate(
                {
                    **state,
                    "draft_review_manifest_path": str(review_manifest_path),
                }
            ),
        }
