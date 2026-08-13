from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.Agents.analyse_code_agent import agent
from app.mmis_global_state import AgentName, DecisionType, FeedbackImpact, HITLLogEntry
from tests.fixtures.global_state_factory import build_global_state


class FakeAnalyseGraph:
    def __init__(self, final_state: dict):
        self.final_state = final_state
        self.initial_state = None

    async def ainvoke(self, initial_state: dict) -> dict:
        self.initial_state = initial_state
        return self.final_state


def _fake_report() -> SimpleNamespace:
    return SimpleNamespace(
        provenance=SimpleNamespace(report_id="report-001"),
        confidence_rollup=SimpleNamespace(
            meets_threshold=True,
            field_level_coverage_pct=100.0,
            threshold_pct=90.0,
            pipeline_overall_tier="HIGH",
            total_elements_identified=4,
            coverage_metrics={"semantic_review_backlog": {"business_rule": {"LOW": 0}}},
        ),
        repository_metadata=SimpleNamespace(file_inventory=["a.sql", "b.sql"]),
    )


def test_source_config_from_global_state_merges_pipeline_defaults() -> None:
    state = build_global_state(
        run_id="run-agent-1",
        target_config={
            "pipeline_name": "Daily Load",
            "source_system": "Informatica",
            "source": {"type": "local", "path": "/repo"},
        },
    )

    source_config = agent._source_config_from_global_state(state)

    assert source_config["type"] == "local"
    assert source_config["path"] == "/repo"
    assert source_config["pipeline_id"] == "run-agent-1"
    assert source_config["pipeline_name"] == "Daily Load"
    assert source_config["source_system"] == "Informatica"


def test_source_config_injects_latest_agent_1_rework_instruction() -> None:
    state = build_global_state(target_config={"source": {"type": "local", "path": "/repo"}})
    state.hitl_log.append(
        HITLLogEntry(
            gate_id="human_gateway",
            reviewer="reviewer@example.com",
            decision=DecisionType.REWORK,
            feedback_impact=FeedbackImpact.SOURCE_ANALYSIS,
            target_agent=AgentName.AGENT_1,
            notes="Parser missed source tables",
            timestamp="2026-01-01T00:00:00Z",
        ),
    )

    source_config = agent._source_config_from_global_state(state)

    instruction = source_config["orchestrator_rework_instruction"]
    assert instruction["target_agent"] == AgentName.AGENT_1.value
    assert instruction["feedback_impact"] == FeedbackImpact.SOURCE_ANALYSIS.value
    assert instruction["notes"] == "Parser missed source tables"


def test_agent_workspace_root_requires_orchestrator_workspace(tmp_path) -> None:
    state = build_global_state(workspace_path=tmp_path / "run-001")

    assert agent._agent_workspace_root(state) == Path(tmp_path / "run-001" / "input" / "agent_1_source")

    with pytest.raises(ValueError, match="workspace_path"):
        agent._agent_workspace_root(build_global_state(workspace_path=None))


@pytest.mark.asyncio
async def test_run_agent_updates_global_manifest_and_analysis_refs(monkeypatch, tmp_path) -> None:
    fake_graph = FakeAnalyseGraph({"report": _fake_report()})
    monkeypatch.setattr(agent, "_get_graph", lambda: fake_graph)
    state = build_global_state(
        run_id="run-agent-1",
        workspace_path=tmp_path / "run-agent-1",
        target_config={"source": {"type": "local", "path": "/repo"}},
    )

    result = await agent.run_agent(state)

    assert result is state
    assert result.manifest_ref.endswith("output/docs/manifest/manifest.json")
    assert result.analysis_report_ref.endswith("output/context/legacy_analysis_report.json")
    assert fake_graph.initial_state["run_id"] == "run-agent-1"
    assert fake_graph.initial_state["workspace_root"] == tmp_path / "run-agent-1" / "input" / "agent_1_source"


@pytest.mark.asyncio
async def test_run_agent_raises_when_graph_produces_no_report(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(agent, "_get_graph", lambda: FakeAnalyseGraph({"report": None}))
    state = build_global_state(
        workspace_path=tmp_path / "run-agent-1",
        target_config={"source": {"type": "local", "path": "/repo"}},
    )

    with pytest.raises(RuntimeError, match="without producing an analysis report"):
        await agent.run_agent(state)
