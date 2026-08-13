from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

try:
    from app.observability.tracing import (
        agent_span,
        get_tracer,
        init_tracing,
        set_span_attributes,
        shutdown_tracing,
    )
except ModuleNotFoundError:
    @contextmanager
    def agent_span(*args: Any, **kwargs: Any) -> Iterator[None]:
        yield None

    def get_tracer() -> None:
        return None

    def init_tracing() -> None:
        return None

    def set_span_attributes(**attrs: Any) -> None:
        return None

    def shutdown_tracing() -> None:
        return None

__all__ = [
    "init_tracing",
    "shutdown_tracing",
    "agent_span",
    "set_span_attributes",
    "get_tracer",
]
