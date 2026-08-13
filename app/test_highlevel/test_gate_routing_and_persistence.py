from __future__ import annotations

import json
import os
import time
from pathlib import Path

from app.Agents.orchestrator.bootstrap import create_initial_state
from app.Agents.orchestrator.config import GateID, OrchestratorConfig
from app.Agents.orchestrator.gates import (
    GateDecision,
    apply_gate_decision,
    create_pending_gate,
)
from app.Agents.orchestrator.hitl import (
    classify_reviewer_feedback,
    current_pending_gate,
    review_artifacts_for_gate,
)
import app.Agents.orchestrator.persistence as persistence
from app.Agents.orchestrator.open_questions import refresh_open_questions_for_node
from app.Agents.orchestrator.persistence import load_state, save_state
from app.Agents.orchestrator.routing import route_after_gate
from app.routers.pipeline import (
    GateDecisionRequest,
    HitlOpenQuestionAnswer,
    StreamCursor,
    _apply_open_question_answers,
    _events_from_state,
    _events_from_trace_files,
    _next_action_for_decision,
    _questions_for_gate,
    _reconcile_recoverable_state,
    _resolve_resume_node,
    _resume_required,
    _status_response,
)
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    ErrorRecord,
    FeedbackImpact,
    GateRecord,
    GateStatus,
    MacroReviewPhase,
    OpenQuestionRecord,
    OpenQuestionStatus,
    PipelineRunEvent,
    RunStatus,
)


def test_rework_routes_to_earliest_affected_agent() -> None:
    state = create_initial_state()
    create_pending_gate(state, GateID.MACRO_GATE_5)

    state = apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.MACRO_GATE_5,
            decision_type=DecisionType.REWORK,
            reviewer="reviewer",
            feedback_impact=FeedbackImpact.ARCHITECTURE,
        ),
    )

    assert (
        state.gates[GateID.MACRO_GATE_5.value].status
        == GateStatus.REWORK_REQUESTED
    )
    assert route_after_gate(state, GateID.MACRO_GATE_5) == "agent_4"
    assert state.rework_instruction is not None
    assert state.rework_instruction["target_agent"] == "agent_4"


def test_reject_routes_to_affected_agent_without_failing_run() -> None:
    state = create_initial_state()
    create_pending_gate(state, GateID.HUMAN_GATEWAY)

    state = apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.HUMAN_GATEWAY,
            decision_type=DecisionType.REJECT,
            reviewer="reviewer",
            feedback_impact=FeedbackImpact.DOCUMENTATION,
            notes="Reject this documentation version and regenerate it.",
        ),
    )

    assert state.status != RunStatus.FAILED
    assert state.gates[GateID.HUMAN_GATEWAY.value].status == GateStatus.REWORK_REQUESTED
    assert route_after_gate(state, GateID.HUMAN_GATEWAY) == "agent_2"
    assert state.rework_instruction is not None
    assert state.rework_instruction["decision"] == "REJECT"
    assert state.rework_instruction["target_agent"] == "agent_2"

def test_escalate_routes_to_pause_marker() -> None:
    state = create_initial_state()
    create_pending_gate(state, GateID.MACRO_GATE_3)

    state = apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.MACRO_GATE_3,
            decision_type=DecisionType.ESCALATE,
            reviewer="reviewer",
            notes="Needs architecture lead review.",
        ),
    )

    assert state.status == RunStatus.BLOCKED
    assert route_after_gate(state, GateID.MACRO_GATE_3) == "__end__"


def test_legacy_failed_rework_gate_still_routes_to_target_agent() -> None:
    state = create_initial_state()
    state.gates[GateID.HUMAN_GATEWAY.value] = GateRecord(
        gate_id=GateID.HUMAN_GATEWAY.value,
        status=GateStatus.FAILED,
        decision=DecisionType.REWORK,
        feedback_impact=FeedbackImpact.DOCUMENTATION,
        target_agent="agent_2",
    )

    assert route_after_gate(state, GateID.HUMAN_GATEWAY) == "agent_2"


def test_decision_requires_pending_gate() -> None:
    state = create_initial_state()

    try:
        apply_gate_decision(
            state,
            GateDecision(
                gate_id=GateID.HUMAN_GATEWAY,
                decision_type=DecisionType.APPROVE,
                reviewer="reviewer",
            ),
        )
    except ValueError as exc:
        assert "has not been opened" in str(exc)
    else:
        raise AssertionError("Expected unopened gate decision to fail")


def test_pending_gate_blocks_resume_even_when_previous_gate_was_approved() -> None:
    state = create_initial_state()
    create_pending_gate(state, GateID.HUMAN_GATEWAY)
    apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.HUMAN_GATEWAY,
            decision_type=DecisionType.APPROVE,
            reviewer="reviewer",
        ),
    )
    create_pending_gate(state, GateID.MACRO_GATE_3)

    assert _resolve_resume_node(state) == "__end__"


def test_agent5_completed_generating_resume_opens_implementation_review() -> None:
    state = create_initial_state()
    state.status = RunStatus.GENERATING
    state.final_artifacts_ref = "workspace/run/output/manifest/agent5_manifest.json"
    state.gates[GateID.MACRO_REVIEW_GATEWAY.value] = GateRecord(
        gate_id=GateID.MACRO_REVIEW_GATEWAY.value,
        status=GateStatus.PASSED,
        decision=DecisionType.APPROVE,
        review_phase=MacroReviewPhase.ARCHITECTURE,
    )
    state.pipeline_run_history.append(
        PipelineRunEvent(
            node_name="agent_5",
            status="COMPLETED",
            timestamp="2026-07-07T10:55:24+00:00",
        )
    )

    assert _resolve_resume_node(state) == "macro_review_gateway"


def test_agent5_failed_manifest_resume_reruns_agent5(tmp_path: Path) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))
    manifest_path = Path(state.workspace_path) / "output" / "manifest" / "agent5_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "agent_name": "etl_developer_agent",
                "quality_gate": "FAIL",
                "recommended_action": "NEEDS_AGENT5_RERUN",
            }
        ),
        encoding="utf-8",
    )
    state.status = RunStatus.GENERATING
    state.final_artifacts_ref = manifest_path.as_posix()
    state.gates[GateID.MACRO_REVIEW_GATEWAY.value] = GateRecord(
        gate_id=GateID.MACRO_REVIEW_GATEWAY.value,
        status=GateStatus.PASSED,
        decision=DecisionType.APPROVE,
        review_phase=MacroReviewPhase.ARCHITECTURE,
    )
    state.pipeline_run_history.append(
        PipelineRunEvent(
            node_name="agent_5",
            status="COMPLETED",
            timestamp="2026-07-07T10:55:24+00:00",
        )
    )

    assert _resolve_resume_node(state) == "agent_5"


def test_implementation_approval_overrides_agent5_rerun_manifest(
    tmp_path: Path,
) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))
    manifest_path = Path(state.workspace_path) / "output" / "manifest" / "agent5_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "agent_name": "etl_developer_agent",
                "quality_gate": "FAIL",
                "recommended_action": "NEEDS_AGENT5_RERUN",
            }
        ),
        encoding="utf-8",
    )
    state.status = RunStatus.GENERATING
    state.final_artifacts_ref = manifest_path.as_posix()
    state.pipeline_run_history.append(
        PipelineRunEvent(
            node_name="agent_5",
            status="COMPLETED",
            timestamp="2026-07-07T10:55:24+00:00",
        )
    )
    create_pending_gate(
        state,
        GateID.MACRO_REVIEW_GATEWAY,
        review_phase=MacroReviewPhase.IMPLEMENTATION,
    )
    apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.MACRO_REVIEW_GATEWAY,
            decision_type=DecisionType.APPROVE,
            reviewer="reviewer",
        ),
    )
    state.status = RunStatus.GENERATING

    assert route_after_gate(state, GateID.MACRO_REVIEW_GATEWAY) == "completed"
    assert _resolve_resume_node(state) == "completed"


def test_interrupted_agent5_resume_without_started_state_becomes_retryable(
    tmp_path: Path,
) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))
    workspace = Path(state.workspace_path)
    logs_dir = workspace / "output" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    (logs_dir / "orchestrator.log").write_text(
        json.dumps(
            {
                "agent": "etl_developer_agent",
                "event": "orchestrator_node_start",
                "node": "agent_5",
                "phase": "forward_engineering",
                "run_id": state.run_id,
                "status": "GENERATING",
                "timestamp_utc": "2026-07-07T21:40:13+00:00",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    state.status = RunStatus.PENDING_REVIEW
    state.final_artifacts_ref = f"{state.workspace_path}/output/manifest/agent5_manifest.json"
    state.gates[GateID.MACRO_REVIEW_GATEWAY.value] = GateRecord(
        gate_id=GateID.MACRO_REVIEW_GATEWAY.value,
        status=GateStatus.PASSED,
        decision=DecisionType.APPROVE,
        review_phase=MacroReviewPhase.IMPLEMENTATION,
        resolved_at="2026-07-07T21:40:12+00:00",
    )

    assert _reconcile_recoverable_state(state)

    assert state.status == RunStatus.FAILED
    assert state.errors[-1].node_name == "agent_5"
    assert state.errors[-1].recoverable is True
    assert _resolve_resume_node(state) == "agent_5"


def test_agent4_empty_manifest_failure_resume_reruns_agent4() -> None:
    state = create_initial_state()
    state.status = RunStatus.FAILED
    state.future_state_brief_ref = "workspace/run/output/docs/business_analysis_agent/future_state.json"
    state.errors.append(
        ErrorRecord(
            error_type="AGENT_EXECUTION_FAILED",
            message="Agent 'architecture_agent' failed: Manifest must contain at least one job.",
            node_name="agent_4",
            recoverable=False,
        )
    )

    assert _reconcile_recoverable_state(state)
    assert state.errors[-1].recoverable is True
    assert _resolve_resume_node(state) == "agent_4"


def test_status_response_overlays_active_agent5_resume(tmp_path: Path) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))
    state.status = RunStatus.PENDING_REVIEW
    workspace = Path(state.workspace_path)
    logs_dir = workspace / "output" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    (workspace / ".resume.lock").write_text(
        json.dumps({"created_at": time.time(), "pid": os.getpid(), "run_id": state.run_id}),
        encoding="utf-8",
    )
    (logs_dir / "orchestrator.log").write_text(
        json.dumps(
            {
                "agent": "etl_developer_agent",
                "event": "orchestrator_node_start",
                "node": "agent_5",
                "phase": "forward_engineering",
                "run_id": state.run_id,
                "status": "GENERATING",
                "timestamp_utc": "2026-07-07T19:22:22.153214+00:00",
            },
        )
        + "\n",
        encoding="utf-8",
    )

    response = _status_response(state)

    assert response.status == "GENERATING"
    assert response.state["pipeline_run_history"][-1]["node_name"] == "agent_5"
    assert response.state["pipeline_run_history"][-1]["status"] == "STARTED"


def test_status_response_hides_error_after_node_recovers() -> None:
    state = create_initial_state()
    state.status = RunStatus.COMPLETED
    state.errors.append(
        ErrorRecord(
            error_type="AGENT_EXECUTION_FAILED",
            message="Agent 'architecture_agent' failed: Manifest must contain at least one job.",
            node_name="agent_4",
            timestamp="2026-07-07T18:18:38+00:00",
        )
    )
    state.pipeline_run_history.extend(
        [
            PipelineRunEvent(
                node_name="agent_4",
                status="FAILED",
                timestamp="2026-07-07T18:18:38+00:00",
            ),
            PipelineRunEvent(
                node_name="agent_4",
                status="COMPLETED",
                timestamp="2026-07-07T19:14:08+00:00",
            ),
            PipelineRunEvent(
                node_name="completed",
                status="COMPLETED",
                timestamp="2026-07-07T19:35:19+00:00",
            ),
        ]
    )

    response = _status_response(state)

    assert response.status == "COMPLETED"
    assert response.errors == []
    assert response.state["errors"] == []


def test_status_response_hides_recoverable_error_after_final_completion() -> None:
    state = create_initial_state()
    state.status = RunStatus.COMPLETED
    state.errors.append(
        ErrorRecord(
            error_type="RuntimeError",
            message="Agent 5 validation worker interrupted after publishing generated artifact snapshot.",
            node_name="agent_5",
            recoverable=True,
            timestamp="2026-07-07T22:33:02+00:00",
        )
    )
    state.pipeline_run_history.extend(
        [
            PipelineRunEvent(
                node_name="agent_5",
                status="FAILED",
                timestamp="2026-07-07T22:33:02+00:00",
            ),
            PipelineRunEvent(
                node_name="completed",
                status="COMPLETED",
                timestamp="2026-07-07T22:33:11+00:00",
            ),
        ]
    )

    response = _status_response(state)

    assert response.status == "COMPLETED"
    assert response.errors == []
    assert response.state["errors"] == []


def test_reconcile_completed_run_clears_saved_errors() -> None:
    state = create_initial_state()
    state.status = RunStatus.COMPLETED
    state.errors.append(
        ErrorRecord(
            error_type="RuntimeError",
            message="Agent 5 validation worker interrupted after publishing generated artifact snapshot.",
            node_name="agent_5",
            recoverable=True,
            timestamp="2026-07-07T22:33:02+00:00",
        )
    )

    assert _reconcile_recoverable_state(state)
    assert state.errors == []


def test_status_response_keeps_current_unrecovered_error() -> None:
    state = create_initial_state()
    state.status = RunStatus.FAILED
    state.errors.append(
        ErrorRecord(
            error_type="AGENT_EXECUTION_FAILED",
            message="Agent 'architecture_agent' failed: Manifest must contain at least one job.",
            node_name="agent_4",
            timestamp="2026-07-07T18:18:38+00:00",
        )
    )
    state.pipeline_run_history.append(
        PipelineRunEvent(
            node_name="agent_4",
            status="FAILED",
            timestamp="2026-07-07T18:18:38+00:00",
        )
    )

    response = _status_response(state)

    assert len(response.errors) == 1
    assert response.errors[0]["node_name"] == "agent_4"


def test_decision_response_helpers_mark_rework_as_resume_required() -> None:
    state = create_initial_state()
    next_node = "agent_2"

    assert _resume_required(next_node)
    assert _next_action_for_decision(state, next_node) == "call_resume"


def test_macro_review_gateway_approval_routes_by_phase() -> None:
    expected_routes = {
        MacroReviewPhase.FUTURE_STATE: "agent_4",
        MacroReviewPhase.ARCHITECTURE: "agent_5",
        MacroReviewPhase.IMPLEMENTATION: "completed",
    }
    for phase, expected_route in expected_routes.items():
        state = create_initial_state()
        create_pending_gate(
            state,
            GateID.MACRO_REVIEW_GATEWAY,
            review_phase=phase,
        )
        apply_gate_decision(
            state,
            GateDecision(
                gate_id=GateID.MACRO_REVIEW_GATEWAY,
                decision_type=DecisionType.APPROVE,
                reviewer="reviewer",
            ),
        )

        assert route_after_gate(state, GateID.MACRO_REVIEW_GATEWAY) == expected_route
        assert (
            state.gates[GateID.MACRO_REVIEW_GATEWAY.value].review_phase
            == phase
        )


def test_macro_review_gateway_rework_routes_to_earliest_affected_agent() -> None:
    state = create_initial_state()
    create_pending_gate(
        state,
        GateID.MACRO_REVIEW_GATEWAY,
        review_phase=MacroReviewPhase.IMPLEMENTATION,
    )
    apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.MACRO_REVIEW_GATEWAY,
            decision_type=DecisionType.REWORK,
            reviewer="reviewer",
            feedback_impact=FeedbackImpact.DOCUMENTATION,
        ),
    )

    assert route_after_gate(state, GateID.MACRO_REVIEW_GATEWAY) == "agent_2"
    assert state.rework_instruction is not None
    assert state.rework_instruction["review_phase"] == "IMPLEMENTATION"


def test_human_gateway_review_artifacts_include_agent_1_and_agent_2_refs() -> None:
    state = create_initial_state()
    state.manifest_ref = "workspace/run/output/docs/manifest/manifest.json"
    state.analysis_report_ref = "workspace/run/output/context/legacy_analysis_report.json"
    state.technical_spec_ref = "workspace/run/output/docs/technical.md"
    state.functional_spec_ref = "workspace/run/output/docs/functional.md"
    state.metadata_sidecar_ref = "workspace/run/output/docs/metadata_sidecar.json"

    artifacts = review_artifacts_for_gate(state, GateID.HUMAN_GATEWAY)

    assert [artifact.owner for artifact in artifacts] == [
        "agent_1",
        "agent_1",
        "agent_2",
        "agent_2",
        "agent_2",
    ]
    assert artifacts[0].artifact_ref == state.analysis_report_ref


def test_feedback_classifier_routes_project_analysis_complaint_to_agent_1() -> None:
    classification = classify_reviewer_feedback(
        "analysis of the project is not done",
        GateID.HUMAN_GATEWAY,
    )

    assert classification.suggested_decision_type == DecisionType.REWORK
    assert classification.suggested_feedback_impact == FeedbackImpact.SOURCE_ANALYSIS
    assert classification.suggested_target_agent == "agent_1"
    assert classification.confidence > 0.45


def test_open_questions_are_filtered_for_current_macro_review_phase() -> None:
    state = create_initial_state()
    state.open_questions = [
        OpenQuestionRecord(
            question_id="future_state_q",
            question="Confirm target platform.",
            source_agent=AgentName.AGENT_3,
            review_phase=MacroReviewPhase.FUTURE_STATE,
        ),
        OpenQuestionRecord(
            question_id="architecture_q",
            question="Confirm network topology.",
            source_agent=AgentName.AGENT_4,
            review_phase=MacroReviewPhase.ARCHITECTURE,
        ),
        OpenQuestionRecord(
            question_id="answered_q",
            question="Already answered.",
            source_agent=AgentName.AGENT_3,
            review_phase=MacroReviewPhase.FUTURE_STATE,
            status=OpenQuestionStatus.ANSWERED,
        ),
    ]

    questions = _questions_for_gate(state, MacroReviewPhase.FUTURE_STATE)

    assert [question.question_id for question in questions] == ["future_state_q"]


def test_agent4_draft_review_does_not_show_final_architecture_questions() -> None:
    state = create_initial_state()
    state.open_questions = [
        OpenQuestionRecord(
            question_id="architecture_final_refs",
            question="Agent 4 architecture review is missing required artifact refs.",
            source_agent=AgentName.AGENT_4,
            review_phase=MacroReviewPhase.ARCHITECTURE,
        ),
        OpenQuestionRecord(
            question_id="draft_review_question",
            question="Confirm the draft migration plan reviewer.",
            source_agent=AgentName.AGENT_4,
            section="agent_4_review.reviewer",
            review_phase=MacroReviewPhase.ARCHITECTURE,
        ),
    ]

    questions = _questions_for_gate(
        state,
        MacroReviewPhase.ARCHITECTURE,
        gate_id=GateID.AGENT_4_REVIEW,
    )

    assert [question.question_id for question in questions] == ["draft_review_question"]


def test_implementation_macro_review_does_not_show_agent5_open_questions() -> None:
    state = create_initial_state()
    state.open_questions = [
        OpenQuestionRecord(
            question_id="agent5_validation",
            question="How should Agent 5 handle a validation failure?",
            source_agent=AgentName.AGENT_5,
            review_phase=MacroReviewPhase.IMPLEMENTATION,
        )
    ]

    questions = _questions_for_gate(
        state,
        MacroReviewPhase.IMPLEMENTATION,
        gate_id=GateID.MACRO_REVIEW_GATEWAY,
    )

    assert questions == []


def test_current_pending_gate_uses_latest_created_at_not_dict_order() -> None:
    state = create_initial_state()
    state.gates[GateID.MACRO_REVIEW_GATEWAY.value] = GateRecord(
        gate_id=GateID.MACRO_REVIEW_GATEWAY.value,
        status=GateStatus.PENDING,
        review_phase=MacroReviewPhase.IMPLEMENTATION,
        created_at="2026-07-07T12:00:00+00:00",
    )
    state.gates[GateID.AGENT_4_REVIEW.value] = GateRecord(
        gate_id=GateID.AGENT_4_REVIEW.value,
        status=GateStatus.PENDING,
        review_phase=MacroReviewPhase.ARCHITECTURE,
        created_at="2026-07-07T08:00:00+00:00",
    )

    gate = current_pending_gate(state)

    assert gate is not None
    assert gate.gate_id == GateID.MACRO_REVIEW_GATEWAY.value
    assert gate.review_phase == MacroReviewPhase.IMPLEMENTATION


def test_gate_decision_request_can_answer_open_questions() -> None:
    state = create_initial_state()
    state.open_questions = [
        OpenQuestionRecord(
            question_id="open_q",
            question="Confirm target platform.",
            source_agent=AgentName.AGENT_3,
            status=OpenQuestionStatus.OPEN,
        ),
        OpenQuestionRecord(
            question_id="answered_q",
            question="Already answered.",
            source_agent=AgentName.AGENT_3,
            status=OpenQuestionStatus.ANSWERED,
        ),
        OpenQuestionRecord(
            question_id="dismissed_q",
            question="No longer relevant.",
            source_agent=AgentName.AGENT_3,
        ),
    ]
    request = GateDecisionRequest(
        decision_type=DecisionType.APPROVE,
        reviewer="reviewer",
        open_question_answers=[
            HitlOpenQuestionAnswer(
                question_id="open_q",
                answer="Use GCP with BigQuery.",
            )
        ],
    )

    _apply_open_question_answers(state, request)

    assert state.open_questions[0].status == OpenQuestionStatus.ANSWERED
    assert state.open_questions[0].answer == "Use GCP with BigQuery."
    assert state.open_questions[0].answered_by == "reviewer"


def test_gate_created_at_is_preserved_after_decision_and_persistence_reload(
    tmp_path: Path,
) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))
    create_pending_gate(
        state,
        GateID.HUMAN_GATEWAY,
        created_at="2026-07-01T00:00:00+00:00",
    )

    state = apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.HUMAN_GATEWAY,
            decision_type=DecisionType.REWORK,
            reviewer="reviewer",
            feedback_impact=FeedbackImpact.DOCUMENTATION,
            timestamp="2026-07-01T00:05:00+00:00",
        ),
    )
    loaded = load_state(save_state(state))
    gate = loaded.gates[GateID.HUMAN_GATEWAY.value]

    assert gate.created_at == "2026-07-01T00:00:00+00:00"
    assert gate.resolved_at == "2026-07-01T00:05:00+00:00"
    assert gate.decision == DecisionType.REWORK
    assert gate.feedback_impact == FeedbackImpact.DOCUMENTATION
    assert loaded.hitl_log[-1].decision == DecisionType.REWORK


def test_stream_events_include_state_history_and_artifacts(tmp_path: Path) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))
    state.analysis_report_ref = f"{state.workspace_path}/output/context/legacy_analysis_report.json"

    cursor = StreamCursor()
    events = _events_from_state(state, cursor)
    second_pass = _events_from_state(state, cursor)

    assert any(event["category"] == "status" for event in events)
    assert any(event["category"] == "orchestrator" for event in events)
    assert any(
        event["payload"].get("artifact_ref_name") == "analysis_report_ref"
        for event in events
        if event["category"] == "artifact"
    )
    assert second_pass == []


def test_stream_events_include_agent_trace_writes(tmp_path: Path) -> None:
    trace_dir = tmp_path / "output" / "docs" / "document_code_agent" / "traces"
    trace_dir.mkdir(parents=True)
    trace_path = trace_dir / "trace_agent2.jsonl"
    trace_path.write_text(
        (
            '{"ts":"2026-07-04T00:00:00+00:00","kind":"event",'
            '"event":"node5.write","payload":{"artifact":"technical_spec",'
            '"path":"spec.md","bytes":42}}\n'
        ),
        encoding="utf-8",
    )

    events = _events_from_trace_files(tmp_path, StreamCursor())

    assert events[0]["category"] == "trace"
    assert events[0]["title"] == "Wrote technical_spec"
    assert events[0]["payload"]["path"] == "spec.md"


def test_save_state_replaces_existing_snapshot_atomically(
    tmp_path: Path,
    monkeypatch,
) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))
    state_path = save_state(state)
    state_path.write_text("previous snapshot", encoding="utf-8")
    state.status = RunStatus.ANALYSING

    def _capture_replace(src: str | Path, dst: str | Path) -> None:
        src_path = Path(src)
        dst_path = Path(dst)
        assert src_path.name.startswith(".state.json.")
        assert src_path.name.endswith(".tmp")
        assert src_path.read_text(encoding="utf-8").lstrip().startswith("{")
        assert dst_path.read_text(encoding="utf-8") == "previous snapshot"
        dst_path.write_text(src_path.read_text(encoding="utf-8"), encoding="utf-8")
        src_path.unlink()

    monkeypatch.setattr(persistence.os, "replace", _capture_replace)

    saved_path = save_state(state)

    assert saved_path == state_path
    assert not list(state_path.parent.glob(".state.json.*.tmp"))
    assert load_state(state_path).status == RunStatus.ANALYSING


def test_agent1_and_agent2_open_questions_are_grouped_for_human_gateway(tmp_path: Path) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))
    workspace = Path(state.workspace_path or "")
    context_dir = workspace / "output" / "context"
    readme_dir = workspace / "output" / "docs" / "readme"
    agent2_dir = workspace / "output" / "docs" / "document_code_agent" / "artifacts" / state.run_id / "v1"
    context_dir.mkdir(parents=True)
    readme_dir.mkdir(parents=True)
    agent2_dir.mkdir(parents=True)

    raw_questions = [
        {
            "description": "The CICS MTO configuration uses a SIT named DEMOSIT.",
            "category": "ambiguous_business_rule",
            "severity": "High",
            "affected_code_reference": {"file_id": "cics_xml", "line": 115, "snippet": "mfCASCICSSIT=DEMOSIT"},
            "suggested_clarification": "Confirm the intended runtime region.",
        },
        {
            "description": "JCL mainframe poll interval is hardcoded to 0.",
            "category": "ambiguous_business_rule",
            "severity": "High",
            "affected_code_reference": {"file_id": "cics_xml", "line": 127, "snippet": "mfCASJCLMainframePollInterval=0"},
            "suggested_clarification": "Confirm scheduler polling behavior.",
        },
        {
            "description": "CUSTOMER-ID field length is inferred from PIC X(6).",
            "category": "ambiguous_business_rule",
            "severity": "High",
            "affected_code_reference": {"file_id": "copybook", "line": 12, "snippet": "05 CUSTOMER-ID PIC X(6)"},
            "suggested_clarification": "Confirm customer identifier format.",
        },
        {
            "description": "Account alternate key browse order is inferred from STARTBR usage.",
            "category": "ambiguous_business_rule",
            "severity": "Medium",
            "affected_code_reference": {"file_id": "program", "line": 88, "snippet": "EXEC CICS STARTBR"},
            "suggested_clarification": "Confirm account browse order.",
        },
    ]
    analysis_report = context_dir / "legacy_analysis_report.json"
    metadata_sidecar = agent2_dir / "metadata_sidecar.json"
    open_questions_md = readme_dir / "open_questions.md"
    analysis_report.write_text(json.dumps({"open_questions": raw_questions}), encoding="utf-8")
    metadata_sidecar.write_text(json.dumps({"open_questions": raw_questions}), encoding="utf-8")
    open_questions_md.write_text("# Open Questions\n", encoding="utf-8")
    state.analysis_report_ref = str(analysis_report)
    state.metadata_sidecar_ref = str(metadata_sidecar)

    refresh_open_questions_for_node(state, "agent_2")

    assert 1 < len(state.open_questions) < len(raw_questions) * 2
    assert all(question.review_phase is None for question in state.open_questions)
    assert all(question.status == OpenQuestionStatus.OPEN for question in state.open_questions)
    assert any(question.section == "human_gateway.open_questions.mainframe_runtime_configuration" for question in state.open_questions)
    assert any(question.section == "human_gateway.open_questions.identity_key_field_formats" for question in state.open_questions)
    runtime_question = next(
        question
        for question in state.open_questions
        if question.section == "human_gateway.open_questions.mainframe_runtime_configuration"
    )
    assert runtime_question.artifact_ref == str(open_questions_md)
    assert "Confirm the mainframe runtime configuration assumptions" in runtime_question.question
    assert "Grouped Agent 1/2 source questions" in (runtime_question.notes or "")
