"""Live JSONL trace writer for the Business Analysis agent."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any


AGENT_NAME = "business_analysis_agent"
_WRITE_LOCK = Lock()


def trace_file_for_output_dir(output_dir: str | Path | None, run_id: str) -> str | None:
    """Return the per-run trace file path when an output directory is known."""

    if output_dir is None:
        return None

    output_path = Path(output_dir)
    trace_root = _business_analysis_root(output_path) / "traces"
    trace_root.mkdir(parents=True, exist_ok=True)
    return str(trace_root / f"trace_{run_id}.jsonl")


def write_trace_event(
    trace_file_ref: str | None,
    *,
    run_id: str,
    node: str,
    phase: str,
    duration_ms: float | None = None,
    note: str | None = None,
) -> None:
    """Append one trace event in the format consumed by the pipeline SSE stream."""

    if not trace_file_ref:
        return

    timestamp = datetime.now(UTC).isoformat()
    span_id = f"{node}:{phase}:{uuid.uuid4().hex}"
    record: dict[str, Any] = {
        "ts": timestamp,
        "run_id": run_id,
        "pipeline_id": run_id,
        "agent_name": AGENT_NAME,
        "span_path": [node],
        "name": node,
        "span_id": span_id,
    }

    if phase == "start":
        record.update(
            {
                "kind": "span_start",
                "payload": {"node": node},
            }
        )
    elif phase == "end":
        record.update(
            {
                "kind": "span_end",
                "duration_ms": duration_ms,
                "status": "error" if note else "ok",
            }
        )
        if note:
            record["error_message"] = note
    else:
        record.update(
            {
                "kind": "event",
                "event": f"{node}.{phase}",
                "payload": {"node": node, "phase": phase, "note": note},
            }
        )

    trace_path = Path(trace_file_ref)
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    with _WRITE_LOCK:
        with trace_path.open("a", encoding="utf-8") as file_obj:
            file_obj.write(json.dumps(record, default=str) + "\n")


def _business_analysis_root(output_path: Path) -> Path:
    for candidate in (output_path, *output_path.parents):
        if candidate.name == "business_analysis_agent":
            return candidate
    return output_path / "business_analysis_agent"
