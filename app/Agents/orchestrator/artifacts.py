from __future__ import annotations

from typing import Optional

from app.Agents.orchestrator.errors import UnauthorizedArtifactRefUpdateError
from app.mmis_global_state import MMISGlobalState


ARTIFACT_REF_OWNERS: dict[str, str | tuple[str, ...]] = {
    "manifest_ref": "agent_1",
    "analysis_report_ref": "agent_1",
    "analysis_markdown_ref": "agent_1",
    "technical_spec_ref": "agent_2",
    "functional_spec_ref": "agent_2",
    "metadata_sidecar_ref": "agent_2",
    "future_state_brief_ref": "agent_3",
    "adrs_ref": "agent_4",
    "architecture_diagram_ref": "agent_4",
    "diagram_ref": "agent_4",
    "migration_plan_ref": "agent_4",
    "build_spec_ref": "agent_4",
    "final_artifacts_ref": ("agent_4", "agent_5"),
    "tech_function_spec_ref": "agent_2",
}

ARTIFACT_REF_FIELDS: tuple[str, ...] = tuple(ARTIFACT_REF_OWNERS)


def get_artifact_refs(state: MMISGlobalState) -> dict[str, Optional[str]]:
    """Return the artifact reference fields from global state."""

    return {
        field_name: getattr(state, field_name)
        for field_name in ARTIFACT_REF_FIELDS
    }


def enforce_artifact_ref_ownership(
    before_refs: dict[str, Optional[str]],
    updated_state: MMISGlobalState,
    owner_node: str,
) -> None:
    """Reject artifact ref updates made by a node that does not own them."""

    changed_fields = _changed_artifact_ref_fields(before_refs, updated_state)
    unauthorized_fields = [
        field_name
        for field_name in changed_fields
        if owner_node not in _owners_for(field_name)
    ]
    if not unauthorized_fields:
        return

    _restore_artifact_refs(updated_state, before_refs, unauthorized_fields)
    raise UnauthorizedArtifactRefUpdateError(
        owner_node=owner_node,
        artifact_refs=unauthorized_fields,
        allowed_refs=[
            field_name
            for field_name, owner in ARTIFACT_REF_OWNERS.items()
            if owner_node in _owners_for(field_name)
        ],
    )


def _owners_for(field_name: str) -> tuple[str, ...]:
    owner = ARTIFACT_REF_OWNERS[field_name]
    if isinstance(owner, tuple):
        return owner
    return (owner,)


def _changed_artifact_ref_fields(
    before_refs: dict[str, Optional[str]],
    updated_state: MMISGlobalState,
) -> list[str]:
    changed_fields: list[str] = []
    for field_name in ARTIFACT_REF_FIELDS:
        if before_refs.get(field_name) != getattr(updated_state, field_name):
            changed_fields.append(field_name)
    return changed_fields


def _restore_artifact_refs(
    state: MMISGlobalState,
    before_refs: dict[str, Optional[str]],
    field_names: list[str],
) -> None:
    for field_name in field_names:
        setattr(state, field_name, before_refs.get(field_name))
