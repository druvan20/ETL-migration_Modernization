from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from typing import Any

from app.Agents.etl_developer_agent.models import Agent5RunStatus


class Agent5StatusStore:
    """In-memory run status store for standalone Agent 5 executions."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._runs: dict[str, Agent5RunStatus] = {}

    def update(
        self,
        run_id: str,
        *,
        status: str,
        stage: str,
        message: str,
        **metadata: Any,
    ) -> Agent5RunStatus:
        now = _utc_now()
        with self._lock:
            current = self._runs.get(run_id)
            payload = current.model_dump() if current else {
                "run_id": run_id,
                "started_at": now,
            }
            payload.update(
                {
                    "status": status,
                    "stage": stage,
                    "message": message,
                    "updated_at": now,
                }
            )
            payload.update({key: value for key, value in metadata.items() if value is not None})
            updated = Agent5RunStatus.model_validate(payload)
            self._runs[run_id] = updated
            return updated

    def get(self, run_id: str) -> Agent5RunStatus | None:
        with self._lock:
            return self._runs.get(run_id)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


agent5_status_store = Agent5StatusStore()
