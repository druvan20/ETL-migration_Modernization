from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.Agents.document_code_agent.config import settings
from app.Agents.document_code_agent.observability.tracer import reset_tracer
from app.Agents.document_code_agent.schemas.analysis_package import AnalysisPackage
from app.Agents.document_code_agent.schemas.migration_context import MigrationContextState


FIXTURES_DIR = (
    Path(__file__).resolve().parents[3]
    / "app"
    / "Agents"
    / "document_code_agent"
    / "tests"
    / "fixtures"
)


@pytest.fixture(autouse=True)
def isolated_document_agent_dirs(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "output_dir", tmp_path / "outputs")
    monkeypatch.setattr(settings, "checkpoint_dir", tmp_path / "checkpoints")
    monkeypatch.setattr(settings, "trace_dir", tmp_path / "traces")
    settings.ensure_dirs()
    reset_tracer()
    yield
    reset_tracer()


@pytest.fixture
def sample_report_dict() -> dict:
    return json.loads((FIXTURES_DIR / "legacy_analysis_report.json").read_text(encoding="utf-8"))


@pytest.fixture
def minimal_report_dict() -> dict:
    return json.loads((FIXTURES_DIR / "minimal_valid_report.json").read_text(encoding="utf-8"))


@pytest.fixture
def malformed_report_dict() -> dict:
    return json.loads((FIXTURES_DIR / "malformed_report.json").read_text(encoding="utf-8"))


@pytest.fixture
def sample_analysis_package(sample_report_dict: dict) -> AnalysisPackage:
    return AnalysisPackage.from_raw_report(sample_report_dict)


@pytest.fixture
def minimal_analysis_package(minimal_report_dict: dict) -> AnalysisPackage:
    return AnalysisPackage.from_raw_report(minimal_report_dict)


@pytest.fixture
def sample_state(sample_analysis_package: AnalysisPackage) -> MigrationContextState:
    return MigrationContextState(
        pipeline_id=sample_analysis_package.pipeline_id,
        analysis_package=sample_analysis_package,
    )
