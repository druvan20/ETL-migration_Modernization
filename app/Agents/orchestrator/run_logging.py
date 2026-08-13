from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.mmis_global_state import MMISGlobalState


logger = logging.getLogger(__name__)
_SAFE_LOG_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


def append_run_log(
    state_or_run_id: MMISGlobalState | str,
    event: str,
    *,
    log_name: str = "orchestrator",
    **fields: Any,
) -> Path | None:
    """Append one run-scoped JSON line under workspace/{run_id}/output/logs."""

    try:
        run_id, workspace_path = _resolve_run_context(state_or_run_id)
        logs_dir = workspace_path / "output" / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = logs_dir / f"{_safe_log_name(log_name)}.log"
        payload = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "run_id": run_id,
            "event": event,
            **{key: _jsonable(value) for key, value in fields.items()},
        }
        with log_path.open("a", encoding="utf-8") as file_obj:
            file_obj.write(json.dumps(payload, sort_keys=True, default=str))
            file_obj.write("\n")
        return log_path
    except Exception:
        logger.debug(
            "Failed to append run log event=%s log_name=%s.",
            event,
            log_name,
            exc_info=True,
        )
        return None


def append_agent_log(
    state: MMISGlobalState,
    agent_name: str,
    event: str,
    **fields: Any,
) -> Path | None:
    """Append one agent-specific JSON line for the current run."""

    payload_fields = dict(fields)
    payload_fields.pop("agent", None)
    return append_run_log(
        state,
        event,
        log_name=agent_name,
        agent=agent_name,
        **payload_fields,
    )


def _resolve_run_context(state_or_run_id: MMISGlobalState | str) -> tuple[str, Path]:
    if isinstance(state_or_run_id, MMISGlobalState):
        run_id = state_or_run_id.run_id
        workspace_path = (
            Path(state_or_run_id.workspace_path)
            if state_or_run_id.workspace_path
            else Path("workspace") / run_id
        )
        return run_id, workspace_path
    run_id = str(state_or_run_id)
    return run_id, Path("workspace") / run_id


def _safe_log_name(value: str) -> str:
    cleaned = _SAFE_LOG_NAME.sub("_", value.strip())
    return cleaned or "orchestrator"


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    return value