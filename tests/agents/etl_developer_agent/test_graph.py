from __future__ import annotations

from pathlib import Path

import pytest

from app.Agents.etl_developer_agent import graph as graph_module
from app.Agents.etl_developer_agent.models import Agent5State, Agent5Status, LLMConfig, ValidationResult, ValidationSeverity
from tests.fixtures.sample_agent5_contracts import sample_build_contract, sample_input_bundle, sample_run_paths, sample_uploaded_file


def test_agent5_langgraph_has_expected_nodes() -> None:
    graph = graph_module.build_agent5_graph()

    assert {
        "initialize_run",
        "load_input",
        "create_run_structure",
        "build_source_indexes",
        "freeze_contract",
        "build_job_evidence",
        "validate_contract",
        "resolve_ir_ambiguity",
        "generate_artifacts",
        "enhance_artifacts",
        "validate_artifacts",
        "plan_repair",
        "repair_artifacts",
        "write_outputs",
        "build_result",
    }.issubset(set(graph.nodes))


def test_agent5_repair_langgraph_has_expected_nodes() -> None:
    graph = graph_module.build_agent5_repair_graph()

    assert {
        "initialize_repair",
        "load_previous_run",
        "create_repair_run_structure",
        "restore_previous_context",
        "plan_repair",
        "repair_artifacts",
        "validate_artifacts",
        "write_outputs",
        "build_result",
    }.issubset(set(graph.nodes))


def test_graph_input_validation_path_rejects_missing_files() -> None:
    with pytest.raises(graph_module.Agent5InputError, match="uploaded mock input"):
        graph_module.load_input_node({"safe_run_id": "run-001", "files": []})


def test_graph_create_run_structure_persists_uploaded_inputs(tmp_path: Path) -> None:
    state = {
        "safe_run_id": "run-001",
        "output_root": tmp_path.as_posix(),
        "files": [sample_uploaded_file()],
        "input_bundle": sample_input_bundle(),
    }

    update = graph_module.create_run_structure_node(state)

    assert update["paths"].input_dir.is_dir()
    assert Path(update["input_refs"][0]).is_file()
    assert update["agent_state"].status == Agent5Status.VALIDATING_INPUT


def test_graph_generation_path_writes_artifacts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(graph_module, "should_use_openai", lambda: False)
    paths = sample_run_paths(tmp_path)
    contract = sample_build_contract(output_root=paths.output_dir)
    agent_state = Agent5State(run_id="run-001", input_bundle=sample_input_bundle(), build_contract=contract)

    update = graph_module.generate_artifacts_node(
        {"safe_run_id": "run-001", "contract": contract, "paths": paths, "agent_state": agent_state}
    )

    assert update["attempts_used"] == 1
    assert {artifact.artifact_type for artifact in update["artifacts"]} >= {
        "pyspark_job",
        "airflow_dag",
        "terraform_main",
        "terraform_variables",
        "pytest_scaffold",
        "developer_notes",
    }
    assert all(Path(artifact.path).is_file() for artifact in update["artifacts"])


def test_graph_validation_path_returns_validation_results(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(graph_module, "_llm_artifact_coverage_results", lambda *args, **kwargs: [])
    paths = sample_run_paths(tmp_path)
    contract = sample_build_contract(output_root=paths.output_dir)
    agent_state = Agent5State(run_id="run-001", input_bundle=sample_input_bundle(), build_contract=contract)
    generated = graph_module.generate_artifacts_node(
        {"safe_run_id": "run-001", "contract": contract, "paths": paths, "agent_state": agent_state}
    )

    update = graph_module.validate_artifacts_node(
        {
            "safe_run_id": "run-001",
            "contract": contract,
            "paths": paths,
            "agent_state": generated["agent_state"],
            "artifacts": generated["artifacts"],
            "attempts_used": 1,
            "validation_results": [],
        }
    )

    assert update["agent_state"].status == Agent5Status.VALIDATING_OUTPUT
    assert update["validation_results"]
    assert {result.check_name for result in update["validation_results"]} >= {"output_dir_exists", "expected_file_exists"}


def test_graph_repair_route_only_when_llm_can_retry() -> None:
    failure = ValidationResult(
        check_name="blocking",
        status="FAIL",
        message="Blocking failure",
        severity=ValidationSeverity.BLOCKING,
    )
    enabled_contract = sample_build_contract(
        llm_config=LLMConfig(enabled=True, provider="openai", model="fake", repair_attempts=2)
    )
    disabled_contract = sample_build_contract()

    assert graph_module.should_repair_or_publish(
        {"validation_results": [failure], "contract": enabled_contract, "attempts_used": 1}
    ) == "repair"
    assert graph_module.should_repair_or_publish(
        {"validation_results": [failure], "contract": disabled_contract, "attempts_used": 1}
    ) == "publish"