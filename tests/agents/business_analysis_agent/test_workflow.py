from __future__ import annotations

import pytest

from app.Agents.business_analysis_agent.graph import workflow
from app.Agents.business_analysis_agent.graph.workflow import (
    BusinessAnalysisExecutionError,
    run_business_analysis_agent,
    run_business_analysis_state,
)
from app.Agents.business_analysis_agent.schemas.outputs import FutureStateDesignBrief


def test_non_langgraph_workflow_returns_successful_state(input_bundle, no_llm_settings) -> None:
    state = run_business_analysis_state(
        input_bundle,
        run_id="ba-state-success",
        persist_artifacts=False,
        settings=no_llm_settings,
        use_langgraph=False,
    )

    assert state["errors"] == []
    assert isinstance(state["final_report"], FutureStateDesignBrief)
    assert state["artifact_refs"] is None


def test_workflow_errors_raise_execution_error(monkeypatch, input_bundle) -> None:
    monkeypatch.setattr(
        workflow,
        "run_business_analysis_state",
        lambda *args, **kwargs: {"errors": [{"message": "worker failed"}], "final_report": None},
    )

    with pytest.raises(BusinessAnalysisExecutionError, match="worker failed"):
        run_business_analysis_agent(input_bundle, run_id="ba-error")


def test_langgraph_enabled_execution_path_uses_supervisor(monkeypatch, input_bundle) -> None:
    from app.Agents.business_analysis_agent.graph import supervisor

    calls = {}

    def fake_langgraph(bundle, *, run_id, persist_artifacts=True, output_dir=None, settings=None):
        calls["run_id"] = run_id
        calls["persist_artifacts"] = persist_artifacts
        calls["bundle"] = bundle
        return {"run_id": run_id, "errors": [], "final_report": "from-langgraph"}

    monkeypatch.setattr(supervisor, "run_business_analysis_langgraph", fake_langgraph)

    state = run_business_analysis_state(
        input_bundle,
        run_id="ba-langgraph",
        persist_artifacts=False,
        use_langgraph=True,
    )

    assert state["final_report"] == "from-langgraph"
    assert calls == {
        "run_id": "ba-langgraph",
        "persist_artifacts": False,
        "bundle": input_bundle,
    }


def test_workflow_persists_artifacts_when_requested(tmp_path, input_bundle, no_llm_settings) -> None:
    state = run_business_analysis_state(
        input_bundle,
        run_id="ba-persist",
        persist_artifacts=True,
        output_dir=tmp_path,
        settings=no_llm_settings,
        use_langgraph=False,
    )

    refs = state["artifact_refs"]
    assert refs is not None
    assert refs["json_ref"].endswith("_future_state_brief.json")
    assert refs["markdown_ref"].endswith("_future_state_brief.md")
