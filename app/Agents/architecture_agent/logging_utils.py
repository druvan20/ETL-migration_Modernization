"""Logging helpers for Agent 4."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
import logging
import sys


LOGGER_NAME = "app.Agents.architecture_agent"
_run_id_context: ContextVar[str] = ContextVar("agent4_run_id", default="-")
_node_context: ContextVar[str] = ContextVar("agent4_node", default="-")
DEFAULT_LOG_FORMAT = (
    "%(asctime)s %(levelname)s %(name)s "
    "[run_id=%(run_id)s node=%(node)s] %(message)s"
)


class Agent4LogContextFilter(logging.Filter):
    """Provide default structured fields for Agent 4 log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "run_id"):
            record.run_id = _run_id_context.get()
        if not hasattr(record, "node"):
            record.node = _node_context.get()
        return True


def get_logger(name: str | None = None) -> logging.Logger:
    """Return an Agent 4 logger."""
    return logging.getLogger(name or LOGGER_NAME)


def configure_logging(log_level: str = "INFO") -> None:
    """Configure console logging for local Agent 4 runs."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(DEFAULT_LOG_FORMAT))
    handler.addFilter(Agent4LogContextFilter())

    logger = logging.getLogger(LOGGER_NAME)
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False


@contextmanager
def log_context(run_id: str | None = None, node: str | None = None) -> Iterator[None]:
    """Temporarily set default Agent 4 log context fields."""
    run_token = _run_id_context.set(run_id or _run_id_context.get())
    node_token = _node_context.set(node or _node_context.get())
    try:
        yield
    finally:
        _node_context.reset(node_token)
        _run_id_context.reset(run_token)
