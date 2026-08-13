from __future__ import annotations

import pytest

from app.Agents.orchestrator import nodes
from app.Agents.orchestrator.config import GateID
from app.mmis_global_state import GateStatus, MacroReviewPhase, RunStatus
from tests.fixtures.global_state_factory import build_global_state


@pytest.mark.asyncio
async def test_run_node_success_path_records_completion(tmp_path) -> None:
    state = build_global_state(run_id="node-success", workspace_path=tmp_path / "node-success")

    def entrypoint(current_state):
        current_state.analysis_report_ref = "output/docs/analysis.json"
        return current_state

    result = await nodes._run_node(
        state,
        node_name="agent_1",
        status=RunStatus.ANALYSING,
        agent_name="fake_agent",
        phase="unit",
        entrypoint=entrypoint,
    )

    assert result.analysis_report_ref == "output/docs/analysis.json"
    assert result.pipeline_run_history[0].status == "STARTED"
    assert result.pipeline_run_history[-1].status == "COMPLETED"
    assert result.errors == []


@pytest.mark.asyncio
async def test_run_node_failure_path_records_error(tmp_path) -> None:
    state = build_global_state(run_id="node-failure", workspace_path=tmp_path / "node-failure")

    def entrypoint(_current_state):
        raise RuntimeError("agent exploded")

    result = await nodes._run_node(
        state,
        node_name="agent_1",
        status=RunStatus.ANALYSING,
        agent_name="fake_agent",
        phase="unit",
        entrypoint=entrypoint,
    )

    assert result.status == RunStatus.FAILED
    assert result.errors[-1].error_type == "AGENT_EXECUTION_FAILED"
    assert "agent exploded" in result.errors[-1].message
    assert result.pipeline_run_history[-1].status == "FAILED"


def test_completed_and_failed_nodes_mark_terminal_status(tmp_path) -> None:
    completed = nodes.completed_node(
        build_global_state(run_id="node-completed", workspace_path=tmp_path / "node-completed"),
    )
    failed = nodes.failed_node(
        build_global_state(run_id="node-failed", workspace_path=tmp_path / "node-failed"),
    )

    assert completed.status == RunStatus.COMPLETED
    assert completed.pipeline_run_history[-1].node_name == "completed"
    assert failed.status == RunStatus.FAILED
    assert failed.pipeline_run_history[-1].node_name == "failed"


def test_human_gateway_opens_pending_review_gate(tmp_path) -> None:
    state = build_global_state(run_id="human-gate", workspace_path=tmp_path / "human-gate")

    result = nodes.human_gateway_node(state)

    gate = result.gates[GateID.HUMAN_GATEWAY.value]
    assert result.status == RunStatus.PENDING_REVIEW
    assert gate.status == GateStatus.PENDING
    assert result.pipeline_run_history[-1].node_name == "human_gateway"


@pytest.mark.parametrize(
    ("completed_node_name", "expected_phase"),
    [
        ("agent_3", MacroReviewPhase.FUTURE_STATE),
        ("agent_4", MacroReviewPhase.ARCHITECTURE),
        ("agent_5", MacroReviewPhase.IMPLEMENTATION),
    ],
)
def test_macro_review_gateway_opens_phase_from_last_completed_agent(
    tmp_path,
    completed_node_name: str,
    expected_phase: MacroReviewPhase,
) -> None:
    state = build_global_state(run_id="macro-gate", workspace_path=tmp_path / "macro-gate")
    nodes._append_run_event(state, completed_node_name, "COMPLETED")

    result = nodes.macro_review_gateway_node(state)

    gate = result.gates[GateID.MACRO_REVIEW_GATEWAY.value]
    assert result.status == RunStatus.PENDING_REVIEW
    assert result.current_review_phase == expected_phase
    assert gate.review_phase == expected_phase
    assert gate.status == GateStatus.PENDING
