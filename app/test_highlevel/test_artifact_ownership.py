from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

from app.Agents.orchestrator.bootstrap import create_initial_state
from app.Agents.orchestrator.config import GateID, OrchestratorConfig
from app.Agents.orchestrator.gates import (
    GateDecision,
    apply_gate_decision,
    create_pending_gate,
)
from app.Agents.orchestrator.nodes import _run_node
from app.Agents.orchestrator.persistence import load_state
from app.Agents.analyse_code_agent.agent import _source_config_from_global_state
from app.Agents.document_code_agent.agent import _run_orchestrator_adapter
from app.Agents.document_code_agent.schemas.analysis_package import AnalysisPackage
from app.mmis_global_state import DecisionType, FeedbackImpact
from app.mmis_global_state import MMISGlobalState, RunStatus


def test_node_may_update_its_owned_artifact_ref() -> None:
    state = create_initial_state()

    def run_agent_1(state: MMISGlobalState) -> MMISGlobalState:
        state.manifest_ref = "workspace/run/output/docs/manifest/manifest.json"
        state.analysis_report_ref = "workspace/run/output/context/legacy_analysis_report.json"
        return state

    result = asyncio.run(
        _run_node(
            state,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="test",
            entrypoint=run_agent_1,
        ),
    )

    assert result.manifest_ref == "workspace/run/output/docs/manifest/manifest.json"
    assert result.analysis_report_ref == "workspace/run/output/context/legacy_analysis_report.json"
    assert result.errors == []


def test_node_cannot_update_artifact_ref_owned_by_another_agent() -> None:
    state = create_initial_state()

    def run_agent_1(state: MMISGlobalState) -> MMISGlobalState:
        state.technical_spec_ref = "workspace/run/output/docs/technical.md"
        return state

    result = asyncio.run(
        _run_node(
            state,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="test",
            entrypoint=run_agent_1,
        ),
    )

    assert result.status == RunStatus.BLOCKED
    assert result.technical_spec_ref is None
    assert result.errors[-1].error_type == "UNAUTHORIZED_ARTIFACT_REF_UPDATE"
    assert result.errors[-1].details["artifact_refs"] == ["technical_spec_ref"]


def test_node_cannot_mutate_orchestrator_owned_state_fields() -> None:
    state = create_initial_state()
    original_run_id = state.run_id

    def run_agent_1(state: MMISGlobalState) -> MMISGlobalState:
        state.run_id = "corrupted"
        state.analysis_report_ref = "workspace/run/output/context/legacy_analysis_report.json"
        return state

    result = asyncio.run(
        _run_node(
            state,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="test",
            entrypoint=run_agent_1,
        ),
    )

    assert result.status == RunStatus.BLOCKED
    assert result.run_id == original_run_id
    assert result.errors[-1].error_type == "UNAUTHORIZED_GLOBAL_STATE_UPDATE"
    assert result.errors[-1].details["fields"] == ["run_id"]


def test_node_supports_async_agent_entrypoint() -> None:
    state = create_initial_state()

    async def run_agent_1(state: MMISGlobalState) -> MMISGlobalState:
        state.manifest_ref = "workspace/run/output/docs/manifest/manifest.json"
        state.analysis_report_ref = "workspace/run/output/context/legacy_analysis_report.json"
        return state

    result = asyncio.run(
        _run_node(
            state,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="test",
            entrypoint=run_agent_1,
        ),
    )

    assert result.analysis_report_ref == "workspace/run/output/context/legacy_analysis_report.json"
    assert result.errors == []


def test_node_persists_started_state_for_live_status(tmp_path: Path) -> None:
    state = create_initial_state(config=OrchestratorConfig(workspace_root=tmp_path))

    def run_agent_1(current: MMISGlobalState) -> MMISGlobalState:
        live_state = load_state(Path(current.workspace_path) / "state.json")

        assert live_state.status == RunStatus.ANALYSING
        assert live_state.pipeline_run_history[-1].node_name == "agent_1"
        assert live_state.pipeline_run_history[-1].status == "STARTED"

        current.manifest_ref = f"{current.workspace_path}/output/docs/manifest/manifest.json"
        current.analysis_report_ref = f"{current.workspace_path}/output/context/legacy_analysis_report.json"
        return current

    result = asyncio.run(
        _run_node(
            state,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="test",
            entrypoint=run_agent_1,
        ),
    )
    persisted = load_state(Path(result.workspace_path) / "state.json")

    assert persisted.pipeline_run_history[-1].node_name == "agent_1"
    assert persisted.pipeline_run_history[-1].status == "COMPLETED"


def test_agent_2_may_update_its_owned_artifact_refs() -> None:
    state = create_initial_state()

    async def run_agent_2(state: MMISGlobalState) -> MMISGlobalState:
        state.technical_spec_ref = "workspace/run/output/docs/technical.md"
        state.functional_spec_ref = "workspace/run/output/docs/functional.md"
        state.metadata_sidecar_ref = "workspace/run/output/docs/metadata_sidecar.json"
        state.tech_function_spec_ref = "workspace/run/output/docs/technical.md"
        return state

    result = asyncio.run(
        _run_node(
            state,
            node_name="agent_2",
            status=RunStatus.DOCUMENTING,
            agent_name="document_code_agent",
            phase="test",
            entrypoint=run_agent_2,
        ),
    )

    assert result.technical_spec_ref == "workspace/run/output/docs/technical.md"
    assert result.functional_spec_ref == "workspace/run/output/docs/functional.md"
    assert result.metadata_sidecar_ref == "workspace/run/output/docs/metadata_sidecar.json"
    assert result.tech_function_spec_ref == "workspace/run/output/docs/technical.md"
    assert result.errors == []


def test_agent_1_source_config_receives_latest_rework_instruction() -> None:
    state = create_initial_state()
    state.target_config = {
        "pipeline_name": "sample",
        "source_system": "Informatica",
        "source": {"type": "github", "repo_url": "https://example.test/repo.git"},
    }
    create_pending_gate(state, GateID.HUMAN_GATEWAY)
    apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.HUMAN_GATEWAY,
            decision_type=DecisionType.REWORK,
            reviewer="reviewer",
            feedback_impact=FeedbackImpact.SOURCE_ANALYSIS,
            notes="Analysis is incomplete.",
        ),
    )

    source_config = _source_config_from_global_state(state)

    assert source_config["orchestrator_rework_instruction"]["target_agent"] == "agent_1"
    assert source_config["orchestrator_rework_instruction"]["notes"] == "Analysis is incomplete."


def test_agent_2_analysis_package_receives_rework_instruction() -> None:
    package = AnalysisPackage.from_raw_report(
        {
            "pipeline_id": "sample",
            "orchestrator_rework_instruction": {
                "target_agent": "agent_2",
                "notes": "Functional spec needs more detail.",
            },
        }
    )

    assert package.orchestrator_rework_instruction == {
        "target_agent": "agent_2",
        "notes": "Functional spec needs more detail.",
    }


def test_agent_2_adapter_updates_live_state_refs(monkeypatch, tmp_path: Path) -> None:
    state = create_initial_state()
    state.workspace_path = str(tmp_path / "workspace" / state.run_id)
    analysis_path = tmp_path / "legacy_analysis_report.json"
    analysis_path.write_text('{"pipeline_id": "sample"}', encoding="utf-8")
    state.analysis_report_ref = str(analysis_path)
    state.technical_spec_ref = "outputs/sample/v1/technical_spec_v1.md"
    state.functional_spec_ref = "outputs/sample/v1/functional_spec_v1.md"
    state.metadata_sidecar_ref = "outputs/sample/v1/metadata_sidecar.json"

    final = SimpleNamespace(
        documentation=SimpleNamespace(
            technical_specification=f"{state.workspace_path}/output/docs/document_code_agent/artifacts/sample/v2/technical_spec_v2.md",
            functional_specification=f"{state.workspace_path}/output/docs/document_code_agent/artifacts/sample/v2/functional_spec_v2.md",
            metadata_sidecar=f"{state.workspace_path}/output/docs/document_code_agent/artifacts/sample/v2/metadata_sidecar.json",
        )
    )
    monkeypatch.setattr(
        "app.Agents.document_code_agent.agent.run_document_code_agent",
        lambda **_: final,
    )

    result = _run_orchestrator_adapter(state)

    assert result is state
    assert state.technical_spec_ref.endswith("v2/technical_spec_v2.md")
    assert state.functional_spec_ref.endswith("v2/functional_spec_v2.md")
    assert state.metadata_sidecar_ref.endswith("v2/metadata_sidecar.json")
    assert state.tech_function_spec_ref == state.technical_spec_ref
