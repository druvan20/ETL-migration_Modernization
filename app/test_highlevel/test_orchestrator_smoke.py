from __future__ import annotations

import json
from pathlib import Path

from app.Agents.orchestrator.bootstrap import create_initial_state
from app.Agents.orchestrator.config import GateConfig, GateID, OrchestratorConfig
from app.Agents.orchestrator.gates import GateDecision, apply_gate_decision, create_pending_gate
from app.Agents.orchestrator.nodes import completed_node, macro_review_gateway_node
from app.Agents.orchestrator.persistence import load_state, save_hitl_log, save_state
from app.Agents.orchestrator.routing import (
    route_after_agent_1,
    route_after_agent_2,
    route_after_agent_3,
    route_after_agent_4,
    route_after_agent_5,
    route_after_human_gateway,
    route_after_macro_review_gateway,
)
from app.mmis_global_state import (
    DecisionType,
    GateStatus,
    MacroReviewPhase,
    MMISGlobalState,
    RunStatus,
)


def test_dummy_full_flow_with_auto_approved_gates(tmp_path: Path) -> None:
    config = OrchestratorConfig(
        workspace_root=tmp_path,
        gates=GateConfig(auto_approve_gates_in_dev=True),
    )
    state = create_initial_state(config=config)

    state = _dummy_agent_1(state)
    assert route_after_agent_1(state) == "agent_2"

    state = _dummy_agent_2(state)
    assert route_after_agent_2(state) == "human_gateway"

    state = _auto_approve_gate(state, GateID.HUMAN_GATEWAY, config)
    assert route_after_human_gateway(state) == "agent_3"

    state = _dummy_agent_3(state)
    assert route_after_agent_3(state) == "macro_review_gateway"

    state = _auto_approve_macro_review(
        state,
        MacroReviewPhase.FUTURE_STATE,
        config,
    )
    assert route_after_macro_review_gateway(state) == "agent_4"

    state = _dummy_agent_4(state)
    assert route_after_agent_4(state) == "macro_review_gateway"

    state = _auto_approve_macro_review(
        state,
        MacroReviewPhase.ARCHITECTURE,
        config,
    )
    assert route_after_macro_review_gateway(state) == "agent_5"

    state = _dummy_agent_5(state)
    assert route_after_agent_5(state) == "macro_review_gateway"

    state = _auto_approve_macro_review(
        state,
        MacroReviewPhase.IMPLEMENTATION,
        config,
    )
    assert route_after_macro_review_gateway(state) == "completed"

    state = completed_node(state)
    assert state.status == RunStatus.COMPLETED
    assert state.final_artifacts_ref is not None
    assert len(state.hitl_log) == 4

    state_path = save_state(state)
    hitl_log_path = save_hitl_log(state)
    loaded = load_state(state_path)

    assert loaded.run_id == state.run_id
    assert loaded.status == RunStatus.COMPLETED
    assert state_path.exists()
    assert hitl_log_path.exists()
    assert len(hitl_log_path.read_text(encoding="utf-8").splitlines()) == 4


def test_implementation_macro_review_requires_human_after_agent5_max_attempts(tmp_path: Path) -> None:
    config = OrchestratorConfig(workspace_root=tmp_path)
    state = create_initial_state(config=config)
    manifest_path = Path(state.workspace_path) / "output" / "manifest" / "agent5_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "agent_name": "etl_developer_agent",
                "quality_gate": "FAIL",
                "recommended_action": "NEEDS_AGENT5_RERUN",
                "generation_attempts": 5,
                "max_generation_attempts": 5,
                "build_contract": {"llm_config": {"repair_attempts": 5}},
            }
        ),
        encoding="utf-8",
    )

    state.status = RunStatus.GENERATING
    state.current_review_phase = MacroReviewPhase.IMPLEMENTATION
    state.final_artifacts_ref = manifest_path.as_posix()

    state = macro_review_gateway_node(state)

    gate = state.gates[GateID.MACRO_REVIEW_GATEWAY.value]
    assert state.status == RunStatus.PENDING_REVIEW
    assert gate.status == GateStatus.PENDING
    assert gate.review_phase == MacroReviewPhase.IMPLEMENTATION
    assert gate.decision is None
    assert gate.reviewer is None
    assert route_after_macro_review_gateway(state) == "__end__"


def _auto_approve_gate(
    state: MMISGlobalState,
    gate_id: GateID,
    config: OrchestratorConfig,
) -> MMISGlobalState:
    assert config.gates.should_auto_approve(gate_id, state.mode)
    create_pending_gate(state, gate_id)
    return apply_gate_decision(
        state,
        GateDecision(
            gate_id=gate_id,
            decision_type=DecisionType.APPROVE,
            reviewer="smoke-test",
            notes="Auto-approved by orchestrator smoke test.",
        ),
    )


def _auto_approve_macro_review(
    state: MMISGlobalState,
    review_phase: MacroReviewPhase,
    config: OrchestratorConfig,
) -> MMISGlobalState:
    assert config.gates.should_auto_approve(
        GateID.MACRO_REVIEW_GATEWAY,
        state.mode,
    )
    create_pending_gate(
        state,
        GateID.MACRO_REVIEW_GATEWAY,
        review_phase=review_phase,
    )
    return apply_gate_decision(
        state,
        GateDecision(
            gate_id=GateID.MACRO_REVIEW_GATEWAY,
            decision_type=DecisionType.APPROVE,
            reviewer="smoke-test",
            notes="Auto-approved by orchestrator smoke test.",
        ),
    )


def _dummy_agent_1(state: MMISGlobalState) -> MMISGlobalState:
    state.status = RunStatus.ANALYSING
    state.manifest_ref = f"{state.workspace_path}/output/docs/manifest/manifest.json"
    state.analysis_report_ref = f"{state.workspace_path}/output/context/legacy_analysis_report.json"
    return state


def _dummy_agent_2(state: MMISGlobalState) -> MMISGlobalState:
    state.status = RunStatus.DOCUMENTING
    state.technical_spec_ref = f"{state.workspace_path}/output/docs/technical_spec_v1.md"
    state.functional_spec_ref = f"{state.workspace_path}/output/docs/functional_spec_v1.md"
    state.metadata_sidecar_ref = f"{state.workspace_path}/output/docs/metadata_sidecar.json"
    return state


def _dummy_agent_3(state: MMISGlobalState) -> MMISGlobalState:
    state.status = RunStatus.DESIGNING
    state.future_state_brief_ref = f"{state.workspace_path}/output/docs/future_state_brief.md"
    return state


def _dummy_agent_4(state: MMISGlobalState) -> MMISGlobalState:
    state.status = RunStatus.PLANNING
    state.migration_plan_ref = f"{state.workspace_path}/output/docs/migration_plan.md"
    state.architecture_diagram_ref = f"{state.workspace_path}/output/docs/architecture.mmd"
    state.build_spec_ref = f"{state.workspace_path}/output/manifest/build_spec.json"
    return state


def _dummy_agent_5(state: MMISGlobalState) -> MMISGlobalState:
    state.status = RunStatus.GENERATING
    state.final_artifacts_ref = f"{state.workspace_path}/output/manifest/output_manifest.json"
    return state
