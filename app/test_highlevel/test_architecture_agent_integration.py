from __future__ import annotations

import json
import pytest
from contextlib import contextmanager
from pathlib import Path

from app.Agents.architecture_agent import agent as agent4_adapter
from app.Agents.architecture_agent.state import derive_artifact_dir
from app.Agents.orchestrator.config import GateID
from app.Agents.orchestrator.errors import AgentReviewPending
from app.Agents.orchestrator.gates import GateDecision, apply_gate_decision
from app.Agents.orchestrator.hitl import review_artifacts_for_gate
from app.Agents.orchestrator.nodes import agent_4_node
from app.Agents.orchestrator.open_questions import refresh_open_questions_for_node
from app.Agents.orchestrator.routing import route_after_gate
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    FeedbackImpact,
    GateRecord,
    GateStatus,
    MacroReviewPhase,
    MMISGlobalState,
    RunStatus,
)


class _FakeGraph:
    def invoke(self, agent_state, config):
        return {
            "manifest_ref": "workspace/run/output/docs/manifest.json",
            "output_paths": {
                "adrs_ref": "workspace/run/output/docs/agent4finalartifacts/architecture_decision_records.md",
                "architecture_diagram_ref": "workspace/run/output/docs/agent4finalartifacts/architecture_diagram.mmd",
                "diagram_ref": "workspace/run/output/docs/agent4finalartifacts/diagrams.json",
                "migration_plan_ref": "workspace/run/output/docs/agent4finalartifacts/migration_plan.md",
                "build_spec_ref": "workspace/run/output/docs/agent4finalartifacts/build_spec.json",
                "final_artifacts_ref": "workspace/run/output/docs/agent4finalartifacts/final_artifacts_manifest.json",
            },
        }


@contextmanager
def _fake_checkpointer(path):
    yield object()


def test_agent4_adapter_maps_architecture_and_handoff_refs(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(agent4_adapter, "open_sqlite_checkpointer", _fake_checkpointer)
    monkeypatch.setattr(agent4_adapter, "build_graph", lambda *args, **kwargs: _FakeGraph())

    technical_md = tmp_path / "technical_spec_v1.md"
    functional_md = tmp_path / "functional_spec_v1.md"
    technical_json = tmp_path / "technical_spec_v1.json"
    functional_json = tmp_path / "functional_spec_v1.json"
    for path in (technical_md, functional_md, technical_json, functional_json):
        path.write_text("{}", encoding="utf-8")

    state = MMISGlobalState(
        run_id="run",
        thread_id="thread",
        status=RunStatus.PENDING_REVIEW,
        entry_agent=AgentName.AGENT_1,
        workspace_path="workspace/run",
        manifest_ref="workspace/run/output/docs/manifest/manifest.json",
        analysis_report_ref="workspace/run/output/context/legacy_analysis_report.json",
        technical_spec_ref=str(technical_md),
        functional_spec_ref=str(functional_md),
        future_state_brief_ref="workspace/run/output/docs/business_analysis/future_state.json",
        final_artifacts_ref="workspace/run/output/manifest/agent5_manifest.json",
    )

    updated = agent4_adapter.run(state)

    assert updated.status == RunStatus.PENDING_REVIEW
    assert updated.entry_agent == AgentName.AGENT_1
    assert updated.workspace_path == "workspace/run"
    assert updated.manifest_ref == "workspace/run/output/docs/manifest/manifest.json"
    assert updated.final_artifacts_ref.endswith("final_artifacts_manifest.json")
    assert updated.build_spec_ref.endswith("build_spec.json")
    assert updated.migration_plan_ref.endswith("migration_plan.md")


def test_agent4_open_questions_are_extracted_from_build_spec(tmp_path: Path) -> None:
    build_spec = tmp_path / "build_spec.json"
    build_spec.write_text(
        json.dumps(
            {
                "implementation_units": [
                    {
                        "unit_id": "pipeline__job",
                        "source_jobs": ["JOB_A"],
                        "hitl_prerequisites": [
                            "Approve production target service binding and sizing.",
                            "Approve retention and purge policy.",
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    state = MMISGlobalState(
        run_id="run",
        workspace_path=str(tmp_path / "workspace" / "run"),
        build_spec_ref=str(build_spec),
        migration_plan_ref=str(tmp_path / "migration_plan.md"),
        architecture_diagram_ref=str(tmp_path / "architecture_diagram.mmd"),
        diagram_ref=str(tmp_path / "diagrams.json"),
        adrs_ref=str(tmp_path / "architecture_decision_records.md"),
    )
    for ref in (
        state.migration_plan_ref,
        state.architecture_diagram_ref,
        state.diagram_ref,
        state.adrs_ref,
    ):
        Path(ref).write_text("ok", encoding="utf-8")

    refresh_open_questions_for_node(state, "agent_4")

    assert len(state.open_questions) == 2
    assert {question.source_agent for question in state.open_questions} == {AgentName.AGENT_4}
    assert {question.review_phase for question in state.open_questions} == {
        MacroReviewPhase.ARCHITECTURE
    }
    assert all(question.blocking for question in state.open_questions)
    assert all("JOB_A" in question.evidence_refs for question in state.open_questions)

def test_agent4_open_questions_are_grouped_by_architecture_topic(tmp_path: Path) -> None:
    build_spec = tmp_path / "build_spec.json"
    build_spec.write_text(
        json.dumps(
            {
                "implementation_units": [
                    {
                        "unit_id": "pipeline__job_a",
                        "source_jobs": ["JOB_A"],
                        "hitl_prerequisites": [
                            "Confirm partitioning strategy for JOB_A."
                        ],
                    },
                    {
                        "unit_id": "pipeline__job_b",
                        "source_jobs": ["JOB_B"],
                        "hitl_prerequisites": [
                            "Confirm partitioning strategy for JOB_B."
                        ],
                    },
                    {
                        "unit_id": "pipeline__job_c",
                        "source_jobs": ["JOB_C"],
                        "hitl_prerequisites": [
                            "Confirm partitioning strategy for JOB_C."
                        ],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    state = MMISGlobalState(
        run_id="run",
        workspace_path=str(tmp_path / "workspace" / "run"),
        build_spec_ref=str(build_spec),
        migration_plan_ref=str(tmp_path / "migration_plan.md"),
        architecture_diagram_ref=str(tmp_path / "architecture_diagram.mmd"),
        diagram_ref=str(tmp_path / "diagrams.json"),
        adrs_ref=str(tmp_path / "architecture_decision_records.md"),
    )
    for ref in (
        state.migration_plan_ref,
        state.architecture_diagram_ref,
        state.diagram_ref,
        state.adrs_ref,
    ):
        Path(ref).write_text("ok", encoding="utf-8")

    refresh_open_questions_for_node(state, "agent_4")

    assert len(state.open_questions) == 1
    question = state.open_questions[0]
    assert "partitioning strategy" in question.question
    assert question.evidence_refs == ["JOB_A", "JOB_B", "JOB_C"]
    assert "Confirm partitioning strategy for JOB_A." in (question.notes or "")
    assert "Confirm partitioning strategy for JOB_B." in (question.notes or "")
    assert "Confirm partitioning strategy for JOB_C." in (question.notes or "")

class _PendingReviewGraph:
    def invoke(self, agent_state, config):
        return {
            "draft_plan_path": "workspace/run/output/docs/migration_plan_draft.md",
            "draft_review_manifest_path": "workspace/run/output/docs/review_manifest.json",
            "output_paths": {},
        }


def test_agent4_adapter_pauses_for_internal_review(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(agent4_adapter, "open_sqlite_checkpointer", _fake_checkpointer)
    monkeypatch.setattr(
        agent4_adapter,
        "build_graph",
        lambda *args, **kwargs: _PendingReviewGraph(),
    )

    state = MMISGlobalState(
        run_id="run",
        thread_id="thread",
        workspace_path="workspace/run",
        analysis_report_ref="workspace/run/output/context/legacy_analysis_report.json",
        technical_spec_ref=str(tmp_path / "technical_spec_v1.json"),
        functional_spec_ref=str(tmp_path / "functional_spec_v1.json"),
        future_state_brief_ref="workspace/run/output/docs/business_analysis/future_state.json",
    )

    with pytest.raises(AgentReviewPending) as exc_info:
        agent4_adapter.run(state)

    assert exc_info.value.gate_id == GateID.AGENT_4_REVIEW.value
    assert exc_info.value.draft_plan_path.endswith("migration_plan_draft.md")
    assert exc_info.value.draft_review_manifest_path.endswith("review_manifest.json")


@pytest.mark.asyncio
async def test_agent4_node_opens_internal_review_gate(monkeypatch) -> None:
    def _raise_pending(state: MMISGlobalState) -> MMISGlobalState:
        raise AgentReviewPending(
            agent_name="architecture_agent",
            gate_id=GateID.AGENT_4_REVIEW.value,
            review_phase="ARCHITECTURE",
            draft_plan_path="workspace/run/output/docs/migration_plan_draft.md",
            draft_review_manifest_path="workspace/run/output/docs/review_manifest.json",
            allowed_sections=["phased_plan", "diagrams"],
            checkpoint_path="workspace/run/state/agent_4_checkpoint.sqlite",
        )

    monkeypatch.setattr(agent4_adapter, "run", _raise_pending)
    state = MMISGlobalState(run_id="run", workspace_path="workspace/run")

    updated = await agent_4_node(state)

    gate = updated.gates[GateID.AGENT_4_REVIEW.value]
    assert updated.status == RunStatus.PENDING_REVIEW
    assert gate.status == GateStatus.PENDING
    assert gate.review_phase == MacroReviewPhase.ARCHITECTURE
    assert route_after_gate(updated, GateID.AGENT_4_REVIEW) == "__end__"
    artifacts = review_artifacts_for_gate(updated, GateID.AGENT_4_REVIEW)
    assert [artifact.artifact_type for artifact in artifacts] == [
        "agent_4_draft_plan",
        "agent_4_review_manifest",
        "agent_4_checkpoint",
    ]


def test_agent4_internal_review_approval_routes_back_to_agent4() -> None:
    state = MMISGlobalState(run_id="run")
    state.gates[GateID.AGENT_4_REVIEW.value] = GateRecord(
        gate_id=GateID.AGENT_4_REVIEW.value,
        status=GateStatus.PENDING,
        review_phase=MacroReviewPhase.ARCHITECTURE,
    )

    apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.AGENT_4_REVIEW,
            decision_type=DecisionType.APPROVE,
            reviewer="architect",
        ),
    )

    assert route_after_gate(state, GateID.AGENT_4_REVIEW) == "agent_4"


def test_agent4_internal_rework_maps_impacted_doc_aliases() -> None:
    state = MMISGlobalState(run_id="run")
    state.gates[GateID.AGENT_4_REVIEW.value] = GateRecord(
        gate_id=GateID.AGENT_4_REVIEW.value,
        status=GateStatus.PENDING,
        review_phase=MacroReviewPhase.ARCHITECTURE,
    )

    apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.AGENT_4_REVIEW,
            decision_type=DecisionType.REWORK,
            reviewer="architect",
            feedback_impact=FeedbackImpact.ARCHITECTURE,
            notes="Please rework the env topology and phased topology sections.",
            amendments=[
                {
                    "artifact_ref": "workspace/run/output/docs/architecture_agent/artifacts/run/v1/env_topology_fragment.md",
                    "section": "Env topology",
                    "field_path": "env_topology_fragment",
                    "requested_value": "Tighten networking and environment topology details.",
                },
                {
                    "artifact_ref": "workspace/run/output/docs/architecture_agent/artifacts/run/v1/phased_plan_fragment.md",
                    "section": "Phased topology",
                    "field_path": "phased_topology",
                    "requested_value": "Tighten phased migration sequencing.",
                },
            ],
        ),
    )

    payload = agent4_adapter._agent4_resume_payload(state)

    assert payload is not None
    assert payload["decision"] == "rejected"
    assert payload["affected_sections"] == ["env_topology", "phased_plan"]
    assert payload["section_feedback"] == {
        "env_topology": "Please rework the env topology and phased topology sections.",
        "phased_plan": "Please rework the env topology and phased topology sections.",
    }


def test_agent4_internal_rework_starts_next_artifact_version() -> None:
    state = MMISGlobalState(run_id="run")
    state.gates[GateID.AGENT_4_REVIEW.value] = GateRecord(
        gate_id=GateID.AGENT_4_REVIEW.value,
        status=GateStatus.REWORK_REQUESTED,
        target_agent=AgentName.AGENT_4,
        review_phase=MacroReviewPhase.ARCHITECTURE,
    )

    assert agent4_adapter._starts_new_agent4_version(state) is True


def test_agent4_create_new_version_advances_even_before_final_manifest(tmp_path: Path) -> None:
    run_id = "run"
    existing = (
        tmp_path
        / run_id
        / "output"
        / "docs"
        / "architecture_agent"
        / "artifacts"
        / run_id
        / "v1"
    )
    existing.mkdir(parents=True)
    (existing / "migration_plan_draft.md").write_text("draft", encoding="utf-8")

    artifact_dir = derive_artifact_dir(
        run_id,
        str(tmp_path),
        create_new_version=True,
    )

    assert artifact_dir.endswith("/v2") or artifact_dir.endswith("\\v2")

def test_agent4_rejected_review_updates_checkpoint_to_next_version(monkeypatch, tmp_path: Path) -> None:
    class _CaptureResumeGraph:
        def __init__(self) -> None:
            self.updates: list[dict] = []

        def update_state(self, config, values):
            self.updates.append(values)

        def invoke(self, agent_state, config):
            return {
                "output_paths": {
                    "adrs_ref": "workspace/run/output/docs/agent4finalartifacts/architecture_decision_records.md",
                    "architecture_diagram_ref": "workspace/run/output/docs/agent4finalartifacts/architecture_diagram.mmd",
                    "diagram_ref": "workspace/run/output/docs/agent4finalartifacts/diagrams.json",
                    "migration_plan_ref": "workspace/run/output/docs/agent4finalartifacts/migration_plan.md",
                    "build_spec_ref": "workspace/run/output/docs/agent4finalartifacts/build_spec.json",
                    "final_artifacts_ref": "workspace/run/output/docs/agent4finalartifacts/final_artifacts_manifest.json",
                }
            }

    graph = _CaptureResumeGraph()
    monkeypatch.setattr(agent4_adapter, "open_sqlite_checkpointer", _fake_checkpointer)
    monkeypatch.setattr(agent4_adapter, "build_graph", lambda *args, **kwargs: graph)

    run_id = "run"
    workspace = tmp_path / run_id
    existing = (
        workspace
        / "output"
        / "docs"
        / "architecture_agent"
        / "artifacts"
        / run_id
        / "v1"
    )
    existing.mkdir(parents=True)
    (existing / "migration_plan_draft.md").write_text("draft", encoding="utf-8")

    technical = tmp_path / "technical_spec_v1.json"
    functional = tmp_path / "functional_spec_v1.json"
    analysis = tmp_path / "legacy_analysis_report.json"
    future = tmp_path / "future_state.json"
    for path in (technical, functional, analysis, future):
        path.write_text("{}", encoding="utf-8")

    state = MMISGlobalState(
        run_id=run_id,
        thread_id="thread",
        workspace_path=str(workspace),
        analysis_report_ref=str(analysis),
        technical_spec_ref=str(technical),
        functional_spec_ref=str(functional),
        future_state_brief_ref=str(future),
    )
    state.gates[GateID.AGENT_4_REVIEW.value] = GateRecord(
        gate_id=GateID.AGENT_4_REVIEW.value,
        status=GateStatus.REWORK_REQUESTED,
        target_agent=AgentName.AGENT_4,
        review_phase=MacroReviewPhase.ARCHITECTURE,
        notes="Reject this draft and regenerate env topology.",
        amendments=[{"section": "Env topology"}],
    )

    agent4_adapter.run(state)

    assert graph.updates
    resume_update = graph.updates[0]
    artifact_dir = resume_update["artifact_dir"]
    assert artifact_dir.endswith("/v2") or artifact_dir.endswith("\\v2")
    assert resume_update["max_critique_iterations"] == 0
    assert resume_update["critique_rejection_count"] == 0
