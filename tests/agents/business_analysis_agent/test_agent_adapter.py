from __future__ import annotations

from pathlib import Path

import pytest

from app.Agents.business_analysis_agent import agent
from app.Agents.business_analysis_agent.graph.workflow import BusinessAnalysisExecutionError
from app.Agents.business_analysis_agent.schemas.loaders import InputLoadError
from tests.fixtures.global_state_factory import build_global_state


def test_adapter_requires_input_refs_and_workspace(tmp_path, mock_paths) -> None:
    with pytest.raises(InputLoadError, match="analysis_report_ref"):
        agent.run(build_global_state(workspace_path=tmp_path / "run"))

    with pytest.raises(InputLoadError, match="technical_spec_ref"):
        agent.run(
            build_global_state(
                workspace_path=tmp_path / "run",
                analysis_report_ref=mock_paths["analysis"].as_posix(),
            ),
        )

    with pytest.raises(InputLoadError, match="functional_spec_ref"):
        agent.run(
            build_global_state(
                workspace_path=tmp_path / "run",
                analysis_report_ref=mock_paths["analysis"].as_posix(),
                technical_spec_ref=mock_paths["technical"].as_posix(),
            ),
        )

    with pytest.raises(InputLoadError, match="workspace_path"):
        agent.run(
            build_global_state(
                analysis_report_ref=mock_paths["analysis"].as_posix(),
                technical_spec_ref=mock_paths["technical"].as_posix(),
                functional_spec_ref=mock_paths["functional"].as_posix(),
            ),
        )


def test_adapter_rejects_missing_input_files(tmp_path, mock_paths) -> None:
    state = build_global_state(
        workspace_path=tmp_path / "run",
        analysis_report_ref=(tmp_path / "missing.json").as_posix(),
        technical_spec_ref=mock_paths["technical"].as_posix(),
        functional_spec_ref=mock_paths["functional"].as_posix(),
    )

    with pytest.raises(InputLoadError, match="input ref does not exist"):
        agent.run(state)


def test_agent_target_config_preserves_existing_config_and_rework() -> None:
    state = build_global_state(
        target_config={"target_platform": "gcp", "region": "us-central1"},
        rework_instruction={"notes": "Prefer Dataproc Serverless"},
    )

    config = agent._agent_target_config(state)

    assert config["target_platform"] == "gcp"
    assert config["region"] == "us-central1"
    assert config["rework_instruction"] == {"notes": "Prefer Dataproc Serverless"}
    assert state.target_config == {"target_platform": "gcp", "region": "us-central1"}


def test_next_output_dir_creates_versions_under_run_workspace(tmp_path) -> None:
    state = build_global_state(run_id="agent3-run", workspace_path=tmp_path / "workspace")

    first = agent._next_output_dir(state)
    second = agent._next_output_dir(state)

    assert first.name == "v1"
    assert second.name == "v2"
    assert first.parent == tmp_path / "workspace" / "output" / "docs" / "business_analysis_agent" / "artifacts" / "agent3-run"
    assert first.is_dir()
    assert second.is_dir()


def test_adapter_updates_future_state_ref_from_workflow(monkeypatch, tmp_path, mock_paths) -> None:
    expected_ref = (tmp_path / "future_state.json").as_posix()

    monkeypatch.setattr(agent, "load_ba_settings", lambda: object())
    monkeypatch.setattr(agent, "load_agent_input_bundle", lambda *args, **kwargs: {"bundle": True})
    monkeypatch.setattr(
        agent,
        "run_business_analysis_state",
        lambda *args, **kwargs: {"artifact_refs": {"json_ref": expected_ref}, "errors": []},
    )

    state = build_global_state(
        run_id="agent3-run",
        workspace_path=tmp_path / "workspace",
        analysis_report_ref=mock_paths["analysis"].as_posix(),
        technical_spec_ref=mock_paths["technical"].as_posix(),
        functional_spec_ref=mock_paths["functional"].as_posix(),
    )

    updated = agent.run(state)

    assert updated is not state
    assert updated.future_state_brief_ref == expected_ref


def test_adapter_raises_when_workflow_reports_errors(monkeypatch, tmp_path, mock_paths) -> None:
    monkeypatch.setattr(agent, "load_ba_settings", lambda: object())
    monkeypatch.setattr(agent, "load_agent_input_bundle", lambda *args, **kwargs: {"bundle": True})
    monkeypatch.setattr(
        agent,
        "run_business_analysis_state",
        lambda *args, **kwargs: {"errors": [{"message": "boom"}]},
    )
    state = build_global_state(
        workspace_path=tmp_path / "workspace",
        analysis_report_ref=mock_paths["analysis"].as_posix(),
        technical_spec_ref=mock_paths["technical"].as_posix(),
        functional_spec_ref=mock_paths["functional"].as_posix(),
    )

    with pytest.raises(BusinessAnalysisExecutionError, match="boom"):
        agent.run(state)


def test_adapter_raises_without_future_state_json_ref(monkeypatch, tmp_path, mock_paths) -> None:
    monkeypatch.setattr(agent, "load_ba_settings", lambda: object())
    monkeypatch.setattr(agent, "load_agent_input_bundle", lambda *args, **kwargs: {"bundle": True})
    monkeypatch.setattr(agent, "run_business_analysis_state", lambda *args, **kwargs: {"artifact_refs": {}, "errors": []})
    state = build_global_state(
        workspace_path=tmp_path / "workspace",
        analysis_report_ref=mock_paths["analysis"].as_posix(),
        technical_spec_ref=mock_paths["technical"].as_posix(),
        functional_spec_ref=mock_paths["functional"].as_posix(),
    )

    with pytest.raises(BusinessAnalysisExecutionError, match="future-state brief JSON"):
        agent.run(state)
