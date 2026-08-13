import json
import os
import time
from pathlib import Path

from app.mmis_global_state import MMISGlobalState, PipelineRunEvent, RunStatus
from app.routers import pipeline as pipeline_router
from app.routers.pipeline import _event_from_trace_record


def test_router_log_trace_events_are_labeled_as_orchestrator() -> None:
    record = {
        "event": "pipeline_status_requested",
        "timestamp_utc": "2026-07-07T15:09:47.243922+00:00",
    }

    event = _event_from_trace_record(Path("workspace/output/logs/orchestrator.log"), record)

    assert event["source"] == "Orchestrator"
    assert event["title"].startswith("Orchestrator ")


def test_hitl_log_trace_events_are_labeled_as_orchestrator() -> None:
    record = {
        "event": "hitl_current",
        "timestamp_utc": "2026-07-07T15:09:47.243922+00:00",
    }

    event = _event_from_trace_record(Path("workspace/output/logs/hitl.log"), record)

    assert event["source"] == "Orchestrator"
    assert event["title"].startswith("Orchestrator ")


def test_agent_log_trace_events_are_labeled_from_agent_log_name() -> None:
    record = {
        "event": "validation.result",
        "timestamp_utc": "2026-07-07T15:09:47.243922+00:00",
    }

    event = _event_from_trace_record(Path("workspace/output/logs/agent_5.log"), record)

    assert event["source"] == "ETL Developer Agent"
    assert event["title"].startswith("ETL Developer Agent ")


def test_stale_agent5_generation_is_marked_recoverable(
    tmp_path,
    monkeypatch,
) -> None:
    workspace = tmp_path / "workspace" / "run-1"
    workspace.mkdir(parents=True)
    lock_path = workspace / ".resume.lock"
    lock_path.write_text(
        json.dumps(
            {
                "run_id": "run-1",
                "pid": os.getpid(),
                "created_at": time.time() - 60,
            },
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(pipeline_router, "API_PROCESS_STARTED_AT", time.time() + 60)

    state = MMISGlobalState(
        run_id="run-1",
        workspace_path=str(workspace),
        status=RunStatus.GENERATING,
        final_artifacts_ref="workspace/run-1/output/manifest/agent5_manifest.json",
        pipeline_run_history=[
            PipelineRunEvent(
                node_name="agent_5",
                status="STARTED",
                timestamp="2026-07-07T14:55:28.640380+00:00",
            ),
        ],
    )

    changed = pipeline_router._mark_stale_agent5_generation_as_interrupted(state)

    assert changed is True
    assert state.status == RunStatus.FAILED
    assert state.errors
    assert state.errors[-1].node_name == "agent_5"
    assert state.errors[-1].recoverable is True
    assert state.pipeline_run_history[-1].node_name == "agent_5"
    assert state.pipeline_run_history[-1].status == "FAILED"
    assert not lock_path.exists()
