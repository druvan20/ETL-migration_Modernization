from __future__ import annotations

from pathlib import Path

import pytest

from app.Agents.business_analysis_agent.graph.workflow import run_business_analysis_agent
from app.Agents.business_analysis_agent.schemas.loaders import load_agent_input_bundle
from app.Agents.business_analysis_agent.settings import BusinessAnalysisAgentSettings


MOCKS = (
    Path(__file__).resolve().parents[3]
    / "app"
    / "Agents"
    / "business_analysis_agent"
    / "mocks"
)


@pytest.fixture
def no_llm_settings() -> BusinessAnalysisAgentSettings:
    return BusinessAnalysisAgentSettings(enable_llm=False)


@pytest.fixture
def mock_paths() -> dict[str, Path]:
    return {
        "analysis": MOCKS / "legacy_analysis_report.json",
        "technical": MOCKS / "technical_spec_v3.md",
        "functional": MOCKS / "functional_spec_v3.md",
    }


@pytest.fixture
def input_bundle(mock_paths: dict[str, Path]):
    return load_agent_input_bundle(
        mock_paths["analysis"],
        mock_paths["technical"],
        mock_paths["functional"],
        target_config={"target_platform": "gcp"},
    )


@pytest.fixture
def future_state_brief(input_bundle, no_llm_settings):
    return run_business_analysis_agent(
        input_bundle,
        run_id="ba-unit-brief",
        persist_artifacts=False,
        settings=no_llm_settings,
        use_langgraph=False,
    )
