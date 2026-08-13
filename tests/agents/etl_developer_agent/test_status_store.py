from __future__ import annotations

from app.Agents.etl_developer_agent.status_store import Agent5StatusStore


def test_status_store_creates_status() -> None:
    store = Agent5StatusStore()

    status = store.update("run-001", status="RUNNING", stage="INITIALISED", message="Started")

    assert status.run_id == "run-001"
    assert status.status == "RUNNING"
    assert status.stage == "INITIALISED"
    assert status.message == "Started"
    assert status.started_at
    assert status.updated_at


def test_status_store_updates_existing_status() -> None:
    store = Agent5StatusStore()
    first = store.update("run-001", status="RUNNING", stage="INITIALISED", message="Started")

    second = store.update(
        "run-001",
        status="PUBLISHED",
        stage="PUBLISHED",
        message="Done",
        quality_gate="PASS",
        generation_attempts=1,
    )

    assert second.started_at == first.started_at
    assert second.status == "PUBLISHED"
    assert second.quality_gate == "PASS"
    assert second.generation_attempts == 1


def test_status_store_reads_status() -> None:
    store = Agent5StatusStore()
    created = store.update("run-001", status="RUNNING", stage="GENERATING", message="Generating")

    assert store.get("run-001") == created


def test_status_store_returns_none_for_missing_status() -> None:
    assert Agent5StatusStore().get("missing") is None