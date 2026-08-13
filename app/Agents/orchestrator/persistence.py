from __future__ import annotations

import os
import time
import uuid
from pathlib import Path
from typing import Any, Iterable

from app.mmis_global_state import HITLLogEntry, MMISGlobalState


STATE_FILENAME = "state.json"
HITL_LOG_FILENAME = "hitl_log.jsonl"
WORKSPACE_DIRS: tuple[str, ...] = (
    "input",
    "output",
    "output/context",
    "output/dags",
    "output/docs",
    "output/logs",
    "output/manifest",
    "output/pyspark",
    "output/terraform",
    "output/tests",
)


def ensure_workspace(state: MMISGlobalState) -> Path:
    """Create the per-run workspace folders if they do not already exist."""

    workspace_path = get_workspace_path(state)
    workspace_path.mkdir(parents=True, exist_ok=True)
    for relative_path in WORKSPACE_DIRS:
        (workspace_path / relative_path).mkdir(parents=True, exist_ok=True)
    return workspace_path


def save_state(state: MMISGlobalState) -> Path:
    """Persist the current state snapshot as workspace/{run_id}/state.json."""

    workspace_path = ensure_workspace(state)
    state_path = workspace_path / STATE_FILENAME
    tmp_path = workspace_path / f".{STATE_FILENAME}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    persisted_state = state.model_copy(deep=True)
    redact_source_credentials(persisted_state.target_config)
    try:
        tmp_path.write_text(
            persisted_state.model_dump_json(indent=2),
            encoding="utf-8",
        )
        _replace_state_file(tmp_path, state_path)
    finally:
        tmp_path.unlink(missing_ok=True)
    return state_path


def _replace_state_file(tmp_path: Path, state_path: Path) -> None:
    for attempt in range(8):
        try:
            os.replace(tmp_path, state_path)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.025 * (attempt + 1))


def load_state(path: str | Path) -> MMISGlobalState:
    """Load MMISGlobalState from a state.json file or workspace directory."""

    resolved_path = Path(path)
    state_path = (
        resolved_path / STATE_FILENAME
        if resolved_path.is_dir()
        else resolved_path
    )
    return MMISGlobalState.model_validate_json(
        state_path.read_text(encoding="utf-8")
    )


def save_hitl_log(state: MMISGlobalState) -> Path:
    """Write the full HITL log as newline-delimited JSON."""

    workspace_path = ensure_workspace(state)
    log_path = workspace_path / HITL_LOG_FILENAME
    _write_jsonl(log_path, state.hitl_log)
    return log_path


def append_hitl_log_entry(
    state: MMISGlobalState,
    entry: HITLLogEntry,
) -> Path:
    """Append one HITL log entry to workspace/{run_id}/hitl_log.jsonl."""

    workspace_path = ensure_workspace(state)
    log_path = workspace_path / HITL_LOG_FILENAME
    with log_path.open("a", encoding="utf-8") as file_obj:
        file_obj.write(entry.model_dump_json())
        file_obj.write("\n")
    return log_path


def get_workspace_path(state: MMISGlobalState) -> Path:
    """Return the configured per-run workspace path."""

    if state.workspace_path:
        return Path(state.workspace_path)
    return Path("workspace") / state.run_id


def redact_source_credentials(target_config: dict[str, Any]) -> None:
    """Remove transient source credentials before state is persisted or returned."""

    source_config = target_config.get("source")
    if not isinstance(source_config, dict):
        return

    for key in ("pat", "token", "github_token", "access_token"):
        source_config.pop(key, None)

    credentials = source_config.get("credentials")
    if isinstance(credentials, dict):
        redacted_credentials = {
            key: value
            for key, value in credentials.items()
            if key not in {"pat", "token", "github_token", "access_token", "password"}
        }
        if redacted_credentials:
            source_config["credentials"] = redacted_credentials
        else:
            source_config.pop("credentials", None)


def _write_jsonl(path: Path, entries: Iterable[HITLLogEntry]) -> None:
    with path.open("w", encoding="utf-8") as file_obj:
        for entry in entries:
            file_obj.write(entry.model_dump_json())
            file_obj.write("\n")
