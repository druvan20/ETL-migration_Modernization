from __future__ import annotations

import pytest

from app.Agents.architecture_agent import agent
from app.Agents.orchestrator.config import GateID
from app.mmis_global_state import AgentName, GateRecord, GateStatus, MacroReviewPhase
from tests.fixtures.global_state_factory import build_global_state


def test_adapter_requires_input_refs_and_workspace(input_ref_files, tmp_path) -> None:
    with pytest.raises(ValueError, match="analysis_report_ref"):
        agent._validate_required_inputs(build_global_state())

    state = build_global_state(
        analysis_report_ref=input_ref_files["analysis"].as_posix(),
        future_state_brief_ref=input_ref_files["brief"].as_posix(),
    )
    with pytest.raises(ValueError, match="technical_spec_ref"):
        agent._validate_required_inputs(state)

    with pytest.raises(TypeError):
        agent._workspace_root(build_global_state(workspace_path=None))


def test_json_ref_conversion_prefers_adjacent_json(tmp_path) -> None:
    md_path = tmp_path / "technical_spec.md"
    json_path = tmp_path / "technical_spec.json"
    md_path.write_text("# spec", encoding="utf-8")
    json_path.write_text("{}", encoding="utf-8")

    assert agent._json_ref(md_path.as_posix()) == json_path.as_posix()
    assert agent._json_ref(json_path.as_posix()) == json_path.as_posix()
    assert agent._json_ref((tmp_path / "missing.md").as_posix()).endswith("missing.md")


def test_llm_environment_switch(monkeypatch) -> None:
    monkeypatch.delenv("AGENT4_ENABLE_LLM_GENERATION", raising=False)
    assert agent._agent4_llm_enabled() is True

    monkeypatch.setenv("AGENT4_ENABLE_LLM_GENERATION", "false")
    assert agent._agent4_llm_enabled() is False

    monkeypatch.setenv("AGENT4_ENABLE_LLM_GENERATION", "YES")
    assert agent._agent4_llm_enabled() is True


def test_adapter_updates_only_owned_ref_fields(monkeypatch, input_ref_files, tmp_path) -> None:
    output_paths = {
        "adrs_ref": "adrs.md",
        "architecture_diagram_ref": "architecture.mmd",
        "diagram_ref": "diagrams.json",
        "migration_plan_ref": "plan.md",
        "build_spec_ref": "build.json",
        "final_artifacts_ref": "manifest.json",
    }

    class FakeGraph:
        def invoke(self, state, _config):
            return {"output_paths": output_paths}

    monkeypatch.setattr(agent, "open_sqlite_checkpointer", lambda _path: _NullContext())
    monkeypatch.setattr(agent, "build_graph", lambda *args, **kwargs: FakeGraph())

    state = build_global_state(
        run_id="agent4-unit",
        workspace_path=tmp_path / "workspace",
        analysis_report_ref=input_ref_files["analysis"].as_posix(),
        technical_spec_ref=input_ref_files["technical"].as_posix(),
        functional_spec_ref=input_ref_files["functional"].as_posix(),
        future_state_brief_ref=input_ref_files["brief"].as_posix(),
        target_config={"keep": "me"},
    )

    updated = agent.run(state)

    for field, value in output_paths.items():
        assert getattr(updated, field) == value
    assert updated.analysis_report_ref == state.analysis_report_ref
    assert updated.future_state_brief_ref == state.future_state_brief_ref
    assert updated.target_config == {"keep": "me"}


def test_rework_gate_starts_new_agent4_version() -> None:
    state = build_global_state(
        gates={
            GateID.AGENT_4_REVIEW.value: GateRecord(
                gate_id=GateID.AGENT_4_REVIEW.value,
                status=GateStatus.REWORK_REQUESTED,
                target_agent=AgentName.AGENT_4,
                review_phase=MacroReviewPhase.ARCHITECTURE,
            )
        }
    )

    assert agent._starts_new_agent4_version(state) is True


class _NullContext:
    def __enter__(self):
        return None

    def __exit__(self, *_args):
        return False
