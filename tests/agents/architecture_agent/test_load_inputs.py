from __future__ import annotations

import json

import pytest

from app.Agents.architecture_agent.nodes.load_inputs import load_inputs


def test_load_inputs_reads_required_refs(input_ref_files, agent4_state) -> None:
    state = {
        **agent4_state,
        "manifest_ref": input_ref_files["manifest"].as_posix(),
        "analysis_report_ref": input_ref_files["analysis"].as_posix(),
        "technical_spec_ref": input_ref_files["technical"].as_posix(),
        "functional_spec_ref": input_ref_files["functional"].as_posix(),
        "future_state_brief_ref": input_ref_files["brief"].as_posix(),
    }

    loaded = load_inputs(state)

    assert loaded["manifest"]["pipelines"]
    assert loaded["analysis_report"]["pipeline_id"] == "pipe_1"
    assert loaded["technical_spec"]["schema_definitions"]
    assert loaded["functional_spec"]["constraints"]
    assert loaded["future_state_brief"]["target_services"]
    assert loaded["canonical_inputs_path"].endswith("canonical_upstream_inputs.json")


def test_load_inputs_fails_clearly_for_missing_refs(input_ref_files, agent4_state) -> None:
    state = {
        **agent4_state,
        "manifest_ref": input_ref_files["manifest"].as_posix(),
        "technical_spec_ref": input_ref_files["technical"].as_posix(),
        "functional_spec_ref": input_ref_files["functional"].as_posix(),
        "future_state_brief_ref": input_ref_files["brief"].as_posix(),
    }
    state.pop("analysis_report_ref", None)

    with pytest.raises(ValueError, match="analysis_report_ref"):
        load_inputs(state)


def test_load_inputs_requires_json_refs(agent4_state, tmp_path, input_ref_files) -> None:
    md_path = tmp_path / "technical.md"
    md_path.write_text("# spec", encoding="utf-8")
    state = {
        **agent4_state,
        "analysis_report_ref": input_ref_files["analysis"].as_posix(),
        "technical_spec_ref": md_path.as_posix(),
        "functional_spec_ref": input_ref_files["functional"].as_posix(),
        "future_state_brief_ref": input_ref_files["brief"].as_posix(),
    }

    with pytest.raises(ValueError, match="non-JSON"):
        load_inputs(state)


def test_load_inputs_derives_manifest_when_missing(input_ref_files, agent4_state) -> None:
    state = {
        **agent4_state,
        "manifest_ref": None,
        "analysis_report_ref": input_ref_files["analysis"].as_posix(),
        "technical_spec_ref": input_ref_files["technical"].as_posix(),
        "functional_spec_ref": input_ref_files["functional"].as_posix(),
        "future_state_brief_ref": input_ref_files["brief"].as_posix(),
    }

    loaded = load_inputs(state)

    assert loaded["manifest_ref"].endswith("manifest.json")
    assert json.loads(open(loaded["manifest_ref"], encoding="utf-8").read())["pipelines"]


def test_load_inputs_supports_combined_agent2_spec(input_ref_files, agent4_state) -> None:
    state = {
        **agent4_state,
        "technical_spec_ref": None,
        "functional_spec_ref": None,
        "tech_function_spec_ref": input_ref_files["combined"].as_posix(),
        "analysis_report_ref": input_ref_files["analysis"].as_posix(),
        "future_state_brief_ref": input_ref_files["brief"].as_posix(),
    }

    loaded = load_inputs(state)

    assert loaded["tech_function_spec"]["technical"]
    assert loaded["technical_spec"] == {}
