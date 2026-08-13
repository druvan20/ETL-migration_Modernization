from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.Agents.orchestrator.errors import UnauthorizedGlobalStateUpdateError
from app.mmis_global_state import MMISGlobalState


PROTECTED_STATE_FIELDS: tuple[str, ...] = (
    "run_id",
    "thread_id",
    "status",
    "mode",
    "entry_agent",
    "stop_after_agent",
    "workspace_path",
    "target_config",
    "trace_context",
    "human_reviewer_pool",
    "gates",
    "hitl_log",
    "current_review_phase",
    "rework_instruction",
    "open_questions",
    "pipeline_run_history",
    "errors",
)


def get_protected_state_fields(state: MMISGlobalState) -> dict[str, Any]:
    """Snapshot fields owned by the global orchestrator."""

    return {
        field_name: deepcopy(getattr(state, field_name))
        for field_name in PROTECTED_STATE_FIELDS
    }


def enforce_protected_state_fields(
    before_fields: dict[str, Any],
    updated_state: MMISGlobalState,
    owner_node: str,
) -> None:
    """Reject agent updates to orchestrator-owned fields."""

    changed_fields = [
        field_name
        for field_name in PROTECTED_STATE_FIELDS
        if before_fields[field_name] != getattr(updated_state, field_name)
    ]
    if not changed_fields:
        return

    _restore_protected_fields(updated_state, before_fields, changed_fields)
    raise UnauthorizedGlobalStateUpdateError(
        owner_node=owner_node,
        fields=changed_fields,
    )


def _restore_protected_fields(
    state: MMISGlobalState,
    before_fields: dict[str, Any],
    field_names: list[str],
) -> None:
    for field_name in field_names:
        setattr(state, field_name, deepcopy(before_fields[field_name]))
