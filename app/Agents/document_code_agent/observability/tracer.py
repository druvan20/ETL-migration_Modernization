# filename: observability/tracer.py

"""Lightweight structured tracer.

Writes JSON-Lines events to a per-run file. Each node opens a child span via
``with tracer.span("node_name", **payload):`` and child events log inside it.
LangSmith / external tracing can hook into the same interface later.
"""
from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from ..config import settings


class Tracer:
    """Append-only structured trace writer."""

    def __init__(self, run_id: str, pipeline_id: str, trace_dir: Path) -> None:
        self.run_id = run_id
        self.pipeline_id = pipeline_id
        self.trace_dir = trace_dir
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.trace_dir / f"trace_{run_id}.jsonl"
        self._span_stack: list[dict[str, Any]] = []

    # -- low-level write ----------------------------------------------------- #
    def _write(self, record: dict[str, Any]) -> None:
        record_full = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "pipeline_id": self.pipeline_id,
            "agent_name": settings.agent_name,
            "span_path": [s["name"] for s in self._span_stack],
            **record,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record_full, default=str) + "\n")

    # -- public API ---------------------------------------------------------- #
    def event(self, event: str, **payload: Any) -> None:
        """Log a single structured event inside the current span."""
        self._write({"kind": "event", "event": event, "payload": payload})

    @contextmanager
    def span(self, name: str, **payload: Any) -> Iterator[dict[str, Any]]:
        """Open a span. Logs span_start and span_end with duration_ms."""
        span_id = str(uuid.uuid4())
        span_ctx = {"name": name, "span_id": span_id, "start": time.perf_counter()}
        self._span_stack.append(span_ctx)
        self._write({"kind": "span_start", "name": name, "span_id": span_id, "payload": payload})
        try:
            yield span_ctx
            duration_ms = (time.perf_counter() - span_ctx["start"]) * 1000
            self._write(
                {
                    "kind": "span_end",
                    "name": name,
                    "span_id": span_id,
                    "duration_ms": round(duration_ms, 2),
                    "status": "ok",
                }
            )
        except Exception as exc:  # noqa: BLE001 — re-raised after logging
            duration_ms = (time.perf_counter() - span_ctx["start"]) * 1000
            self._write(
                {
                    "kind": "span_end",
                    "name": name,
                    "span_id": span_id,
                    "duration_ms": round(duration_ms, 2),
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                }
            )
            raise
        finally:
            self._span_stack.pop()


_tracer_singleton: Tracer | None = None


def get_tracer(run_id: str | None = None, pipeline_id: str = "unknown") -> Tracer:
    """Return a process-level tracer, creating it on first call."""
    global _tracer_singleton
    if _tracer_singleton is None:
        _tracer_singleton = Tracer(
            run_id=run_id or str(uuid.uuid4()),
            pipeline_id=pipeline_id,
            trace_dir=settings.trace_dir,
        )
    return _tracer_singleton


def reset_tracer() -> None:
    """For tests only — drop the singleton so a fresh tracer is built next call."""
    global _tracer_singleton
    _tracer_singleton = None
