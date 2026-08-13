from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.Agents.orchestrator.persistence import (
    HITL_LOG_FILENAME,
    STATE_FILENAME,
    WORKSPACE_DIRS,
    ensure_workspace,
    load_state,
    save_hitl_log,
    save_state,
)
from app.mmis_global_state import DecisionType, HITLLogEntry, RunStatus
from tests.fixtures.global_state_factory import build_global_state


def test_save_state_creates_workspace_and_loads_round_trip(tmp_path) -> None:
    state = build_global_state(
        run_id="persist-001",
        workspace_path=tmp_path / "persist-001",
        status=RunStatus.DESIGNING,
        future_state_brief_ref="output/docs/future_state.md",
    )

    state_path = save_state(state)
    loaded = load_state(state_path)

    assert state_path.name == STATE_FILENAME
    assert loaded.run_id == "persist-001"
    assert loaded.status == RunStatus.DESIGNING
    assert loaded.future_state_brief_ref == "output/docs/future_state.md"


def test_load_state_accepts_workspace_directory(tmp_path) -> None:
    state = build_global_state(run_id="persist-002", workspace_path=tmp_path / "persist-002")
    save_state(state)

    loaded = load_state(tmp_path / "persist-002")

    assert loaded.run_id == "persist-002"


def test_missing_state_raises_file_not_found(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_state(tmp_path / "missing" / STATE_FILENAME)


@pytest.mark.parametrize("content", ["not-json", json.dumps({"run_id": 123})])
def test_corrupt_or_invalid_state_raises_validation_error(tmp_path, content: str) -> None:
    state_path = tmp_path / STATE_FILENAME
    state_path.write_text(content, encoding="utf-8")

    with pytest.raises(ValidationError):
        load_state(state_path)


def test_ensure_workspace_and_save_hitl_log(tmp_path) -> None:
    state = build_global_state(run_id="persist-003", workspace_path=tmp_path / "persist-003")
    state.hitl_log.append(
        HITLLogEntry(
            gate_id="human_gateway",
            reviewer="reviewer@example.com",
            decision=DecisionType.APPROVE,
            timestamp="2026-01-01T00:00:00Z",
        ),
    )

    workspace = ensure_workspace(state)
    log_path = save_hitl_log(state)

    assert all((workspace / relative_path).is_dir() for relative_path in WORKSPACE_DIRS)
    assert log_path.name == HITL_LOG_FILENAME
    assert log_path.read_text(encoding="utf-8").strip()
