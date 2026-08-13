from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from app.mmis_global_state import GateRecord, GateStatus, MMISGlobalState, RunStatus


DEFAULT_RUN_ID = "run-001"
DEFAULT_GATE_ID = "test_gate"


def build_global_state(
    *,
    run_id: str = DEFAULT_RUN_ID,
    workspace_path: str | Path | None = None,
    status: RunStatus | str = RunStatus.INITIALISED,
    target_config: dict[str, Any] | None = None,
    gate_status: GateStatus | str | None = None,
    gate_id: str = DEFAULT_GATE_ID,
    gates: dict[str, GateRecord | dict[str, Any]] | None = None,
    artifact_refs: dict[str, Any] | None = None,
    **overrides: Any,
) -> MMISGlobalState:
    """Build a valid MMISGlobalState for unit tests.

    Artifact refs can be passed either as explicit keyword overrides
    (for example build_spec_ref="...") or through artifact_refs.
    """

    payload: dict[str, Any] = {
        "run_id": run_id,
        "status": status,
        "workspace_path": Path(workspace_path).as_posix() if workspace_path is not None else None,
        "target_config": deepcopy(target_config) if target_config is not None else {},
    }

    if gate_status is not None:
        payload["gates"] = {
            gate_id: GateRecord(gate_id=gate_id, status=gate_status),
        }

    if gates is not None:
        payload["gates"] = deepcopy(gates)

    if artifact_refs:
        payload.update(deepcopy(artifact_refs))

    payload.update(deepcopy(overrides))
    return MMISGlobalState(**payload)