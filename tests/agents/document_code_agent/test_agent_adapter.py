from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.Agents.document_code_agent import agent
from app.Agents.document_code_agent.schemas.migration_context import DocumentationRefs
from tests.fixtures.global_state_factory import build_global_state


def test_agent_adapter_requires_analysis_report_ref() -> None:
    with pytest.raises(ValueError, match="analysis_report_ref"):
        agent._run_orchestrator_adapter(build_global_state(workspace_path="workspace/run"))


def test_agent_adapter_requires_workspace_path(tmp_path) -> None:
    report_path = tmp_path / "legacy_analysis_report.json"
    report_path.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="workspace_path"):
        agent._run_orchestrator_adapter(build_global_state(analysis_report_ref=report_path.as_posix()))


def test_agent_adapter_requires_existing_analysis_report(tmp_path) -> None:
    state = build_global_state(
        workspace_path=tmp_path / "run",
        analysis_report_ref=(tmp_path / "missing.json").as_posix(),
    )

    with pytest.raises(FileNotFoundError, match="analysis_report_ref not found"):
        agent._run_orchestrator_adapter(state)


def test_agent_adapter_updates_global_document_refs(monkeypatch, tmp_path) -> None:
    report_path = tmp_path / "legacy_analysis_report.json"
    report_path.write_text("{}", encoding="utf-8")

    def fake_run_document_code_agent(*, analysis_package_path, output_root, rework_instruction):
        assert Path(analysis_package_path) == report_path
        assert Path(output_root) == tmp_path / "run" / "output" / "docs" / "document_code_agent"
        assert rework_instruction is None
        return SimpleNamespace(
            documentation=DocumentationRefs(
                technical_specification="tech.md",
                functional_specification="func.md",
                metadata_sidecar="metadata.json",
            ),
        )

    monkeypatch.setattr(agent, "run_document_code_agent", fake_run_document_code_agent)
    state = build_global_state(
        workspace_path=tmp_path / "run",
        analysis_report_ref=report_path.as_posix(),
    )

    result = agent._run_orchestrator_adapter(state)

    assert result.technical_spec_ref == "tech.md"
    assert result.functional_spec_ref == "func.md"
    assert result.metadata_sidecar_ref == "metadata.json"
    assert result.tech_function_spec_ref == "tech.md"

