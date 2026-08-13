from __future__ import annotations

from pathlib import Path

from app.mmis_global_state import GateStatus, MMISGlobalState, RunStatus
from tests.fixtures.global_state_factory import build_global_state


def test_build_global_state_returns_valid_default_state() -> None:
    state = build_global_state()

    assert isinstance(state, MMISGlobalState)
    assert state.run_id == "run-001"
    assert state.status == RunStatus.INITIALISED
    assert state.workspace_path is None
    assert state.target_config == {}


def test_build_global_state_supports_core_overrides(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace" / "custom-run"
    target_config = {"pipeline_name": "claims_pipeline", "runtime": "pyspark"}

    state = build_global_state(
        run_id="custom-run",
        workspace_path=workspace,
        status=RunStatus.GENERATING,
        target_config=target_config,
    )

    assert state.run_id == "custom-run"
    assert state.workspace_path == workspace.as_posix()
    assert state.status == RunStatus.GENERATING
    assert state.target_config == target_config


def test_build_global_state_supports_artifact_ref_overrides() -> None:
    state = build_global_state(
        artifact_refs={"build_spec_ref": "workspace/run/build_spec.json"},
        migration_plan_ref="workspace/run/migration_plan.md",
    )

    assert state.build_spec_ref == "workspace/run/build_spec.json"
    assert state.migration_plan_ref == "workspace/run/migration_plan.md"


def test_build_global_state_supports_gate_status_override() -> None:
    state = build_global_state(gate_id="macro_review", gate_status=GateStatus.PENDING)

    assert state.gates["macro_review"].gate_id == "macro_review"
    assert state.gates["macro_review"].status == GateStatus.PENDING


def test_build_global_state_accepts_explicit_gates_over_gate_status() -> None:
    state = build_global_state(
        gate_status=GateStatus.PENDING,
        gates={"human_review": {"gate_id": "human_review", "status": "PASSED"}},
    )

    assert list(state.gates) == ["human_review"]
    assert state.gates["human_review"].status == GateStatus.PASSED