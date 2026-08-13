from __future__ import annotations

import json

import pytest

from app.Agents.business_analysis_agent.schemas.inputs import TransformationStep
from app.Agents.business_analysis_agent.schemas.loaders import InputLoadError, load_agent_input_bundle


def test_load_agent_input_bundle_reads_valid_documents(mock_paths) -> None:
    bundle = load_agent_input_bundle(
        mock_paths["analysis"],
        mock_paths["technical"],
        mock_paths["functional"],
        target_config={"target_platform": "gcp"},
    )

    assert bundle.legacy_analysis_report.pipeline_id
    assert "target_platform" in bundle.target_config
    assert bundle.technical_spec_md.strip()
    assert bundle.functional_spec_md.strip()


def test_load_agent_input_bundle_reports_missing_documents(tmp_path, mock_paths) -> None:
    with pytest.raises(InputLoadError, match="technical_spec_md not found"):
        load_agent_input_bundle(
            mock_paths["analysis"],
            tmp_path / "missing.md",
            mock_paths["functional"],
        )


def test_load_agent_input_bundle_reports_invalid_json(tmp_path, mock_paths) -> None:
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")

    with pytest.raises(InputLoadError, match="not valid JSON"):
        load_agent_input_bundle(bad_json, mock_paths["technical"], mock_paths["functional"])


def test_input_schema_normalizes_operation_aliases_and_missing_segments(input_bundle) -> None:
    raw_step = input_bundle.legacy_analysis_report.transformation_steps[0].model_dump(mode="json")
    raw_step["operation_type"] = "aggregation"
    raw_step["segment_id"] = None

    normalized = TransformationStep.model_validate(raw_step)

    assert normalized.operation_type.value == "aggregate"
    assert normalized.segment_id == "segment_unknown"


def test_loader_reports_schema_validation_errors(tmp_path, mock_paths) -> None:
    invalid_report = tmp_path / "invalid_report.json"
    invalid_report.write_text(json.dumps({"pipeline_id": "too-small"}), encoding="utf-8")

    with pytest.raises(InputLoadError, match="schema validation"):
        load_agent_input_bundle(invalid_report, mock_paths["technical"], mock_paths["functional"])
