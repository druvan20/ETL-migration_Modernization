"""Checkpoint helpers for local Agent 4 graph runs."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.Agents.architecture_agent.logging_utils import get_logger
from app.Agents.architecture_agent.tools.fs_tools import ensure_dir

logger = get_logger(__name__)


def default_checkpoint_path(run_id: str, workspace_path: str | None = None) -> Path:
    """Return the default SQLite checkpoint path for an Agent 4 run."""
    workspace_root = Path(workspace_path) if workspace_path else Path("workspace")
    return workspace_root / run_id / "state" / "agent_4_checkpoint.sqlite"


def _load_sqlite_saver() -> Any:
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "SQLite checkpointing requires the langgraph-checkpoint-sqlite package. "
            "It is already listed in requirements.txt; rebuild or refresh the Docker "
            "image before running Agent 4 with checkpointing enabled."
        ) from exc
    return SqliteSaver


@contextmanager
def open_sqlite_checkpointer(path: str | Path) -> Iterator[Any]:
    """Open a LangGraph SQLite checkpointer for the provided file path."""
    checkpoint_path = Path(path)
    ensure_dir(checkpoint_path.parent)
    SqliteSaver = _load_sqlite_saver()

    if hasattr(SqliteSaver, "from_conn_string"):
        saver_context = SqliteSaver.from_conn_string(str(checkpoint_path))
        if hasattr(saver_context, "__enter__"):
            with saver_context as saver:
                logger.info("Opened SQLite checkpointer: %s.", checkpoint_path)
                yield saver
            return
        logger.info("Opened SQLite checkpointer: %s.", checkpoint_path)
        yield saver_context
        return

    connection = sqlite3.connect(str(checkpoint_path), check_same_thread=False)
    try:
        logger.info("Opened SQLite checkpointer: %s.", checkpoint_path)
        yield SqliteSaver(connection)
    finally:
        connection.close()
