from __future__ import annotations

import ast
import json
import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.Agents.etl_developer_agent.generators import (
    _sanitize_developer_notes,
    _terraform_json_to_hcl_if_needed,
    build_template_bundle,
    generate_all_artifacts,
)
from app.Agents.etl_developer_agent.contract_validator import validate_build_contract
from app.Agents.etl_developer_agent.llm_client import Agent5LLMError, _build_generation_prompt, _build_repair_prompt, _extract_json_object
from app.Agents.etl_developer_agent.migration_ir import build_pipeline_migration_ir
from app.Agents.etl_developer_agent.models import (
    Agent5InputBundle,
    ArtifactRef,
    BuildContract,
    GeneratedArtifactBundle,
    LLMConfig,
    RunPaths,
    SourceDocument,
    UploadedMockFile,
    ValidationResult,
)
from app.Agents.etl_developer_agent.runner import Agent5Runner
from app.Agents.etl_developer_agent.validator import (
    _dag_application_reference_deployable,
    _extract_gcs_bucket_names,
    _pipeline_kind,
    _ir_operation_outputs_align_targets,
    _pyspark_function_imports_match_usage,
    _pyspark_preserves_derived_columns,
    _pipeline_specific_pyspark_checks,
    _test_business_rule_failure_message,
    _tests_cover_production_edge_cases,
    _terraform_is_native_hcl,
    validate_generated_artifacts,
)
from app.main import app

agent5_router = importlib.import_module("app.Agents.etl_developer_agent.router")
agent5_graph = importlib.import_module("app.Agents.etl_developer_agent.graph")
agent5_runner = importlib.import_module("app.Agents.etl_developer_agent.runner")


@pytest.fixture(autouse=True)
def _disable_real_llm(monkeypatch) -> None:
    monkeypatch.setenv("AGENT5_LLM_ENABLED", "false")
    monkeypatch.setenv("AGENT5_SEMANTIC_ENHANCEMENT_ENABLED", "false")


def _mock_payload() -> dict:
    return {
        "pipeline_id": "customer_orders_migration",
        "pipeline_name": "Customer Orders Migration",
        "target_stack": {
            "runtime": "pyspark",
            "orchestrator": "airflow",
            "storage": "gcs",
            "warehouse": "bigquery",
            "iac": "terraform",
        },
        "source": {"tables": [{"name": "legacy_orders"}]},
        "target": {"tables": [{"name": "curated_orders"}]},
        "transformations": [{"name": "derive_net_amount", "expression": "gross_amount - discount"}],
        "quality_rules": [{"name": "order_id_not_null", "column": "order_id", "rule": "not_null"}],
        "orchestration": {"schedule": "@daily", "retries": 2},
        "infrastructure": {"region": "US"},
        "sample_data": [{"order_id": "A001", "gross_amount": 100, "discount": 5}],
    }


def test_valid_mock_input_generates_full_folder_structure(tmp_path: Path) -> None:
    runner = Agent5Runner(output_root=tmp_path)
    result = runner.run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="demo_agent5_run",
    )

    output_root = Path(result.output_root)
    assert result.quality_gate == "PASS"
    assert (output_root / "pyspark" / "customer_orders_migration_job.py").is_file()
    assert (output_root / "dags" / "customer_orders_migration_dag.py").is_file()
    assert (output_root / "terraform" / "main.tf").is_file()
    assert (output_root / "terraform" / "variables.tf").is_file()
    assert (output_root / "tests" / "test_customer_orders_migration_transformations.py").is_file()
    assert Path(result.manifest_ref).is_file()
    assert Path(result.validation_report_ref).is_file()
    assert Path(result.summary_ref).is_file()


def test_agent5_langgraph_has_expected_nodes() -> None:
    graph = agent5_graph.build_agent5_graph()
    node_names = set(graph.nodes)
    assert {
        "initialize_run",
        "load_input",
        "create_run_structure",
        "freeze_contract",
        "validate_contract",
        "resolve_ir_ambiguity",
        "generate_artifacts",
        "validate_artifacts",
        "plan_repair",
        "repair_artifacts",
        "write_outputs",
        "build_result",
    }.issubset(node_names)


def test_agent5_repair_langgraph_has_expected_nodes() -> None:
    graph = agent5_graph.build_agent5_repair_graph()
    node_names = set(graph.nodes)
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
    }.issubset(node_names)
    assert all("review" not in node_name.lower() for node_name in node_names)


def _semantic_contract_with_pipeline(pipeline: dict) -> BuildContract:
    payload = _mock_payload()
    return BuildContract(
        run_id="semantic_contract",
        pipeline_id="semantic_contract",
        pipeline_name="Semantic Contract",
        dag_id="semantic_contract_dag",
        pyspark_job_file="semantic_contract_job.py",
        dag_file="semantic_contract_dag.py",
        test_file="test_semantic_contract_transformations.py",
        terraform_files=["main.tf", "variables.tf"],
        output_root="output",
        schedule="@daily",
        retries=2,
        target_stack=payload["target_stack"],
        source=payload["source"],
        target=payload["target"],
        transformations=[],
        quality_rules=[],
        infrastructure=payload["infrastructure"],
        sample_data=[],
        pipelines=[pipeline],
        llm_config=LLMConfig(enabled=False, provider="template", model="template"),
    )


def test_contract_semantic_validation_fails_unreachable_columns_before_generation() -> None:
    contract = _semantic_contract_with_pipeline(
        {
            "pipeline_id": "missing_column_pipeline",
            "migration_ir": {
                "sources": [{"source": "orders", "columns": [{"name": "order_id"}, {"name": "gross_amount"}]}],
                "targets": [{"name": "curated_orders", "columns": [{"name": "order_id"}]}],
                "operations": [
                    {"type": "filter", "condition": {"column": "missing_status", "operator": "=", "value": "COMPLETE"}}
                ],
            },
        }
    )

    failed_checks = {result.check_name for result in validate_build_contract(contract) if result.status == "FAIL"}

    assert "contract_column_lineage_reachability" in failed_checks


def test_explicit_target_column_mapping_satisfies_contract_without_pausing_generation() -> None:
    contract = _semantic_contract_with_pipeline(
        {
            "pipeline_id": "explicit_column_mapping",
            "migration_ir": {
                "sources": [{"name": "SRC", "columns": [{"name": "Surname"}]}],
                "targets": [{"name": "OUT", "columns": [{"name": "NAME", "source": "Surname", "mapping_type": "map_column"}]}],
                "operations": [{"type": "read", "source": "SRC"}, {"type": "write", "target": "OUT"}],
            },
        }
    )

    failed_checks = {result.check_name for result in validate_build_contract(contract) if result.status == "FAIL"}
    assert "contract_target_schema_consistency" not in failed_checks


def test_migration_ir_uses_schema_refs_when_source_table_match_is_indirect() -> None:
    ir = build_pipeline_migration_ir(
        pipeline_id="driver",
        source_job_name="driver",
        pipeline_name="Driver COBOL pipeline",
        target_outputs=["driver_curated"],
        implementation_note="Move COBOL driver balances into curated output.",
        acceptance_criteria=[],
        transformations=[
            {
                "name": "driver",
                "source_job_name": "driver",
                "schema_refs": ["CUST-ID", "BALANCE-OUT", "BRE-INP-INPUT-STRUCTURE"],
                "target_outputs": ["driver_curated"],
            }
        ],
        quality_rules=[],
        migration_actions=[],
        source_inventory=["driver"],
        schema_definitions=[],
    )

    source_columns = {column["name"] for column in ir["sources"][0]["columns"]}
    target_columns = {column["name"] for column in ir["targets"][0]["columns"]}

    assert {"CUST_ID", "BALANCE_OUT", "BRE_INP_INPUT_STRUCTURE"}.issubset(source_columns)
    assert {"CUST_ID", "BALANCE_OUT"}.issubset(target_columns)
    assert source_columns != {"record_id", "value"}


def test_template_generation_uses_business_schema_and_exact_pytest_assertions() -> None:
    pipeline = {
        "pipeline_id": "driver",
        "target_outputs": ["driver_curated"],
        "source_evidence": {"source_files": [{"path": "driver.cbl"}]},
        "migration_ir": {
            "sources": [
                {
                    "source": "driver",
                    "columns": [
                        {"name": "CUST_ID", "type": "string"},
                        {"name": "BALANCE_OUT", "type": "double"},
                    ],
                }
            ],
            "targets": [
                {
                    "name": "driver_curated",
                    "columns": [
                        {"name": "CUST_ID", "type": "string"},
                        {"name": "BALANCE_OUT", "type": "double"},
                    ],
                }
            ],
            "operations": [
                {"type": "read", "source": "driver"},
                {"type": "filter", "condition": {"column": "BALANCE_OUT", "operator": ">", "value": 0}},
                {"type": "rank", "order_by": [{"column": "CUST_ID", "direction": "asc"}], "alias": "row_number"},
                {"type": "write", "target": "driver_curated"},
            ],
        },
    }
    contract = _semantic_contract_with_pipeline(pipeline)
    bundle = build_template_bundle(contract)
    pyspark_code = bundle.pyspark_jobs["driver_job.py"]
    pytest_code = bundle.pytest_files["test_driver_transformations.py"]

    from app.Agents.etl_developer_agent.validator import (
        _ir_schema_not_error_metadata_only,
        _ir_schema_not_generic_when_evidence_exists,
        _tests_are_structural_only,
        _tests_assert_exact_outputs,
        _tests_cover_pipeline_business_rules,
    )

    assert "CUST_ID" in pyspark_code
    assert "BALANCE_OUT" in pyspark_code
    assert _ir_schema_not_generic_when_evidence_exists(pipeline, pyspark_code)
    assert _ir_schema_not_error_metadata_only(pipeline)
    assert "expected_rows" in pytest_code
    assert "expected = expected_rows[0]" in pytest_code
    assert "set(['driver_curated']).issubset(set(outputs))" not in pytest_code
    assert not _tests_are_structural_only(pytest_code)
    assert _tests_assert_exact_outputs(pytest_code)
    assert _tests_cover_pipeline_business_rules(pytest_code, pipeline)


def test_contract_semantic_validation_allows_joined_sources_to_supply_downstream_columns() -> None:
    contract = _semantic_contract_with_pipeline(
        {
            "pipeline_id": "joined_aggregate_pipeline",
            "migration_ir": {
                "sources": [
                    {"source": "customer", "columns": [{"name": "CustomerId"}, {"name": "Gender"}]},
                    {"source": "balance", "columns": [{"name": "CustomerId"}, {"name": "Balance"}]},
                ],
                "targets": [{"name": "balance_by_gender", "columns": [{"name": "Gender"}, {"name": "sum_Balance"}]}],
                "operations": [
                    {
                        "type": "join",
                        "left_source": "customer",
                        "right_source": "balance",
                        "conditions": [{"left_column": "CustomerId", "right_column": "CustomerId"}],
                    },
                    {
                        "type": "aggregate",
                        "group_by": ["Gender"],
                        "metrics": [{"function": "sum", "column": "Balance", "alias": "sum_Balance"}],
                    },
                ],
            },
        }
    )

    failed_checks = {result.check_name for result in validate_build_contract(contract) if result.status == "FAIL"}

    assert "contract_source_resolution" not in failed_checks
    assert "contract_column_lineage_reachability" not in failed_checks


def test_migration_ir_canonicalizes_operation_columns_to_source_symbols() -> None:
    ir = build_pipeline_migration_ir(
        pipeline_id="wf_lowercase",
        source_job_name="wf_lowercase",
        pipeline_name="Lowercase Source",
        target_outputs=["Q1"],
        implementation_note="Implement balance total by gender.",
        acceptance_criteria=["Target output produces total Balance grouped by Gender."],
        transformations=[
            {
                "source_tables": ["customers"],
                "source_columns": ["gender", "balance"],
                "pseudocode": "GROUP rows BY Gender COMPUTE sum(Balance)",
            }
        ],
        quality_rules=[],
        migration_actions=[],
        source_inventory=[{"name": "customers"}],
        schema_definitions=[],
    )

    source_columns = {column["name"] for column in ir["sources"][0]["columns"]}
    aggregate = next(operation for operation in ir["operations"] if operation["type"] == "aggregate")

    assert {"Gender", "Balance"}.issubset(source_columns)
    assert aggregate["group_by"] == ["Gender"]
    assert aggregate["metrics"][0]["column"] == "Balance"


def test_manifest_references_existing_files(tmp_path: Path) -> None:
    runner = Agent5Runner(output_root=tmp_path)
    result = runner.run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="manifest_check",
    )

    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    assert manifest["recommended_action"] == "ACCEPTABLE_FOR_REVIEW"
    assert manifest["generation_attempts"] == 1
    assert manifest["prompt_version"] == "agent5_artifact_generation_v3"
    assert manifest["quality_gate_policy_version"] == "agent5_quality_gate_v3"
    assert manifest["llm_enabled"] is False
    for artifact in manifest["artifacts"]:
        assert Path(artifact["path"]).exists()


def test_missing_json_input_returns_clear_http_error() -> None:
    client = TestClient(app)
    response = client.post(
        "/agent5/generate",
        files=[("files", ("notes.txt", b"not json", "text/plain"))],
        data={"run_id": "missing_json"},
    )

    assert response.status_code == 400
    assert "At least one .json file" in response.json()["detail"]


def test_endpoint_success_generates_run_status_response(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        agent5_router,
        "Agent5Runner",
        lambda status_callback=None: Agent5Runner(output_root=tmp_path, status_callback=status_callback),
    )
    client = TestClient(app)

    response = client.post(
        "/agent5/generate",
        files=[
            (
                "files",
                ("agent5_mock_input.json", json.dumps(_mock_payload()).encode("utf-8"), "application/json"),
            )
        ],
        data={"run_id": "api_success"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["quality_gate"] == "PASS"
    assert body["recommended_action"] == "ACCEPTABLE_FOR_REVIEW"
    assert Path(body["manifest_ref"]).is_file()

    status_response = client.get("/agent5/runs/api_success/status")
    assert status_response.status_code == 200
    status_body = status_response.json()
    assert status_body["status"] == "PUBLISHED"
    assert status_body["stage"] == "PUBLISHED"
    assert status_body["quality_gate"] == "PASS"
    assert status_body["recommended_action"] == "ACCEPTABLE_FOR_REVIEW"


def test_endpoint_repair_uses_previous_output_context(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.airflow_dag = bundle.airflow_dag.replace(
                f'PYSPARK_JOB_URI = "gs://customer-orders-migration-code/jobs/{contract.pyspark_job_file}"',
                f'PYSPARK_JOB_URI = "/opt/airflow/jobs/{contract.pyspark_job_file}"',
            )
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            assert repair_plan
            assert "dag_application_reference_deployable" in repair_plan["failed_checks"]
            current_bundle.airflow_dag = current_bundle.airflow_dag.replace(
                f'PYSPARK_JOB_URI = "/opt/airflow/jobs/{contract.pyspark_job_file}"',
                f'PYSPARK_JOB_URI = "gs://customer-orders-migration-code/jobs/{contract.pyspark_job_file}"',
            )
            return current_bundle

    monkeypatch.setenv("AGENT5_MAX_GENERATION_ATTEMPTS", "1")
    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    failed_result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="repair_source",
    )
    assert failed_result.quality_gate == "FAIL"

    monkeypatch.setenv("AGENT5_MAX_GENERATION_ATTEMPTS", "2")
    monkeypatch.setattr(
        agent5_router,
        "Agent5Runner",
        lambda status_callback=None: Agent5Runner(output_root=tmp_path, status_callback=status_callback),
    )
    client = TestClient(app)

    response = client.post(
        "/agent5/runs/repair_source/repair",
        data={"repair_run_id": "repair_source_fixed"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == "repair_source_fixed"
    assert body["quality_gate"] == "PASS"
    manifest = json.loads(Path(body["manifest_ref"]).read_text(encoding="utf-8"))
    assert manifest["traceability"]["parent_run_id"] == "repair_source"
    assert manifest["repair_history"][0]["target_artifacts"] == ["airflow_dag"]

    status_response = client.get("/agent5/runs/repair_source_fixed/status")
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "PUBLISHED"


def test_openai_artifact_generator_path_is_used(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.developer_notes = "llm generated"
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="llm_generation",
    )

    pyspark_code = (Path(result.output_root) / "pyspark" / "customer_orders_migration_job.py").read_text(
        encoding="utf-8"
    )
    assert result.quality_gate == "PASS"
    assert "generated_by_llm" not in pyspark_code
    assert "def apply_transformations" in pyspark_code


def test_upstream_documents_can_be_synthesized_into_input_bundle(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.developer_notes = "llm generated"
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    class FakeInputSynthesizer:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def synthesize(self, documents: list[SourceDocument]) -> Agent5InputBundle:
            payload = _mock_payload()
            payload["pipeline_id"] = "synthesized_pipeline"
            bundle = Agent5InputBundle.model_validate(payload)
            bundle.upstream_documents = documents
            return bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIInputSynthesizer", FakeInputSynthesizer)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="technical_spec.md",
                content=b"# Technical Specification\nTransform customer orders.",
            ),
            UploadedMockFile(
                filename="migration_plan.md",
                content=b"# Migration Plan\nUse PySpark, Airflow, BigQuery, GCS, Terraform.",
            ),
        ],
        run_id="synthesized_docs",
    )

    assert result.quality_gate == "PASS"
    assert (Path(result.output_root) / "pyspark" / "synthesized_pipeline_job.py").is_file()


def test_placeholder_values_fail_quality_gate(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.airflow_dag = bundle.airflow_dag.replace("demo-data-platform", "your-gcp-project")
            bundle.terraform_variables = bundle.terraform_variables.replace(
                'type        = string',
                'type        = string\n  default     = "your-gcp-project"',
                1,
            )
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    payload = _mock_payload()
    payload["infrastructure"] = {
        "project_id": "demo-data-platform",
        "region": "us-central1",
        "gcs_buckets": {
            "raw": "customer-orders-raw",
            "processed": "customer-orders-processed",
        },
        "bigquery_dataset": "customer_orders_curated",
    }

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(payload).encode("utf-8"),
            )
        ],
        run_id="placeholder_failure",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert result.recommended_action == "NEEDS_AGENT5_RERUN"
    assert "generated_artifacts_no_placeholders" in failed_checks
    assert "terraform_no_placeholders" in failed_checks


def test_generated_tests_must_import_from_pyspark_not_scripts(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pytest_tests = bundle.pytest_tests.replace('"pyspark"', '"scripts"')
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="bad_generated_test_import",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "tests_import_generated_job" in failed_checks


def test_natural_language_schedule_is_normalized_to_airflow_cron(tmp_path: Path) -> None:
    payload = _mock_payload()
    payload["orchestration"] = {"schedule": "03:00 UTC daily", "retries": 2}

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(payload).encode("utf-8"),
            )
        ],
        run_id="schedule_normalized",
    )

    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    dag_code = (Path(result.output_root) / "dags" / "customer_orders_migration_dag.py").read_text(
        encoding="utf-8"
    )
    assert result.quality_gate == "PASS"
    assert manifest["build_contract"]["schedule"] == "0 3 * * *"
    assert 'schedule="0 3 * * *"' in dag_code


def test_targeted_repair_fixes_bad_dag_schedule(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.airflow_dag = bundle.airflow_dag.replace('schedule="0 3 * * *"', 'schedule_interval="3 0 * * *"')
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            assert repair_plan
            assert repair_plan["target_artifacts"] == ["airflow_dag"]
            assert "dag_schedule_and_retries" in repair_plan["failed_checks"]
            current_bundle.airflow_dag = current_bundle.airflow_dag.replace(
                'schedule_interval="3 0 * * *"',
                'schedule="0 3 * * *"',
            )
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    payload = _mock_payload()
    payload["orchestration"] = {"schedule": "03:00 UTC daily", "retries": 2}

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(payload).encode("utf-8"),
            )
        ],
        run_id="targeted_schedule_repair",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    assert result.quality_gate == "PASS"
    assert report["repair_history"][0]["target_artifacts"] == ["airflow_dag"]


def test_synthesized_gcs_bucket_names_are_normalized(tmp_path: Path) -> None:
    payload = _mock_payload()
    payload["infrastructure"] = {
        "gcs_buckets": {
            "raw": "customer_orders_migration-raw",
            "processed": "customer_orders_migration-processed",
        }
    }

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(payload).encode("utf-8"),
            )
        ],
        run_id="gcs_bucket_normalized",
    )

    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    assert result.quality_gate == "PASS"
    assert manifest["build_contract"]["infrastructure"]["gcs_buckets"]["raw"] == "customer-orders-migration-raw"
    assert (
        manifest["build_contract"]["infrastructure"]["gcs_buckets"]["processed"]
        == "customer-orders-migration-processed"
    )


def test_dag_gcs_bucket_validation_resolves_simple_constants() -> None:
    dag_code = """
GCS_BUCKET = 'retail-ops-code'
PYSPARK_URI = f'gs://{GCS_BUCKET}/jobs/customer_orders_daily_curated_job.py'
ARGS = ['--processed-output', 'gs://retail-ops-processed/customer_orders_daily/']
"""

    assert _extract_gcs_bucket_names(dag_code) == {"retail-ops-code", "retail-ops-processed"}


def test_dag_deployability_accepts_direct_dataproc_keyword_uri() -> None:
    dag_code = """
from airflow.providers.google.cloud.operators.dataproc import DataprocSubmitJobOperator

run_job = DataprocSubmitJobOperator(
    task_id="run_customer_orders_daily_curated",
    main_python_file_uri="gs://retail-ops-code/jobs/customer_orders_daily_curated_job.py",
    cluster_name="retail-ops-etl-cluster",
)
"""

    assert _dag_application_reference_deployable(dag_code)


def test_developer_notes_sanitizer_removes_placeholder_word() -> None:
    notes = "Removed all placeholder references and placeholder-like values."

    sanitized = _sanitize_developer_notes(notes)

    assert "placeholder" not in sanitized.lower()
    assert "non-concrete" in sanitized


def test_inventory_quality_validator_accepts_is_not_null_filters() -> None:
    code = """
def apply_quality_rules(df):
    return (
        df.filter(F.col("sku_id").isNotNull())
        .filter(F.col("warehouse_id").isNotNull())
    )
movement_type = "SALE"
snapshot_date = "snapshot_date"
on_hand_quantity = "on_hand_quantity"
sku_id = "sku_id"
warehouse_id = "warehouse_id"
groupBy = "groupBy"
join = "join"
"""

    checks = {
        name: passed
        for name, passed, _success_message, _failure_message in _pipeline_specific_pyspark_checks(
            code,
            {"pipeline_id": "inventory_snapshot_daily"},
        )
    }

    assert checks["pyspark_inventory_quality_rules"] is True


def test_pyspark_function_import_validator_catches_missing_direct_helpers() -> None:
    invalid_code = """
from pyspark.sql.functions import col

def apply_transformations(df):
    return df.withColumn("signed_quantity", when(col("movement_type") == "SALE", -1).otherwise(1))
"""
    valid_code = """
from pyspark.sql.functions import col, when

def apply_transformations(df):
    return df.withColumn("signed_quantity", when(col("movement_type") == "SALE", -1).otherwise(1))
"""

    assert not _pyspark_function_imports_match_usage(invalid_code)
    assert _pyspark_function_imports_match_usage(valid_code)


def test_pyspark_preserve_validator_allows_star_after_derived_columns() -> None:
    code = """
def apply_transformations(orders_df, customers_df):
    orders_df = (
        orders_df
        .withColumn("order_date", F.to_date("order_ts"))
        .withColumn("net_amount", F.col("gross_amount") - F.col("discount_amount"))
    )
    return orders_df.join(customers_df, "customer_id", "left").select(orders_df["*"], customers_df["segment"])
"""

    assert _pyspark_preserves_derived_columns(code, {"pipeline_id": "customer_orders_daily_curated"})


def test_edge_case_validator_accepts_exact_field_assertions() -> None:
    payment_test = """
def test_payment_reconciliation():
    payments_data = [("P-CAPTURED", "O-002", "CAPTURED", "PayProvider")]
    refunds_data = [("R-001", "P-CAPTURED", "COMPLETED", Decimal("10.00"))]
    processed_df = apply_quality_rules(apply_transformations(payments_df, refunds_df)).collect()
    assert len(processed_df) == 1
    assert processed_df[0]["net_settled_amount"] == Decimal("40.00")
    assert processed_df[0]["provider"] == "PayProvider"
"""

    assert _tests_cover_production_edge_cases(payment_test, {"pipeline_id": "payment_refunds_reconciliation"})


def test_unexpected_managed_files_fail_validation(tmp_path: Path) -> None:
    from app.Agents.etl_developer_agent.validator import _validate_no_unexpected_managed_files

    runner = Agent5Runner(output_root=tmp_path)
    result = runner.run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="unexpected_file_guard",
    )
    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    contract = BuildContract.model_validate(manifest["build_contract"])
    stale_test = Path(result.output_root) / "tests" / "test_legacy_extra_transformations.py"
    stale_test.write_text("def test_stale():\n    assert True\n", encoding="utf-8")

    checks = _validate_no_unexpected_managed_files(contract, Path(result.output_root))

    assert checks[0].status == "FAIL"
    assert "test_legacy_extra_transformations.py" in checks[0].message


def test_repair_merge_preserves_non_failing_pipeline_artifacts() -> None:
    previous_bundle = GeneratedArtifactBundle(
        pyspark_job="single",
        airflow_dag="single",
        terraform_main="tf",
        terraform_variables="vars",
        pytest_tests="tests",
        developer_notes="notes",
        pyspark_jobs={
            "alpha_pipeline_job.py": "alpha passing job",
            "beta_pipeline_job.py": "beta old failing job",
        },
        airflow_dags={
            "alpha_pipeline_dag.py": "alpha passing dag",
            "beta_pipeline_dag.py": "beta passing dag",
        },
        pytest_files={
            "test_alpha_pipeline_transformations.py": "alpha passing tests",
            "test_beta_pipeline_transformations.py": "beta passing tests",
        },
    )
    repaired_bundle = previous_bundle.model_copy(deep=True)
    repaired_bundle.pyspark_jobs = {
        "alpha_pipeline_job.py": "alpha accidentally changed job",
        "beta_pipeline_job.py": "beta repaired job",
    }
    validation_results = [
        ValidationResult(
            check_name="pyspark_function_imports_match_usage",
            status="FAIL",
            message="Missing helper import",
            path="output/pyspark/beta_pipeline_job.py",
        )
    ]

    merged = agent5_graph._merge_repaired_bundle(
        previous_bundle,
        repaired_bundle,
        validation_results,
        {"target_artifacts": ["pyspark_job"]},
    )

    assert merged.pyspark_jobs["alpha_pipeline_job.py"] == "alpha passing job"
    assert merged.pyspark_jobs["beta_pipeline_job.py"] == "beta repaired job"
    assert merged.airflow_dags == previous_bundle.airflow_dags
    assert merged.pytest_files == previous_bundle.pytest_files


def test_pipeline_edge_case_validator_accepts_exact_domain_rows_for_mvp() -> None:
    inventory_test = """
def expected_data(spark_session):
    expected_data = [("SKU-001", "W-001", "2023-10-25", 5)]
    return spark_session.createDataFrame(expected_data, ["sku_id", "warehouse_id", "snapshot_date", "on_hand_quantity"])

def test_apply_transformations():
    input_rows = [("M-001", "SKU-001", "W-001", "RECEIPT", 10), ("M-002", "SKU-001", "W-001", "SALE", 5)]
    assert expected_data
"""
    payment_test = """
def expected_data(spark_session):
    expected_data = [("P-001", "O-001", "ProviderA", "CAPTURED", "COMPLETED", "net_settled_amount")]
    return spark_session.createDataFrame(expected_data, ["payment_id", "order_id", "provider", "payment_status", "refund_status", "net_settled_amount"])

def test_apply_transformations():
    assert expected_data
"""

    from app.Agents.etl_developer_agent.validator import _tests_cover_production_edge_cases

    assert _tests_cover_production_edge_cases(inventory_test, {"pipeline_id": "inventory_snapshot_daily"})
    assert _tests_cover_production_edge_cases(payment_test, {"pipeline_id": "payment_refunds_reconciliation"})


def test_malformed_llm_json_raises_agent5_error() -> None:
    malformed_output = 'Here is JSON: {"developer_notes": "ok"\n  "pyspark_job": "bad"}'

    with pytest.raises(Agent5LLMError):
        _extract_json_object(malformed_output)


def test_bare_dag_pyspark_main_fails_quality_gate(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.airflow_dag = bundle.airflow_dag.replace(
                f'PYSPARK_JOB_URI = "gs://customer-orders-migration-code/jobs/{contract.pyspark_job_file}"',
                f'PYSPARK_JOB_URI = "/opt/airflow/jobs/{contract.pyspark_job_file}"',
            )
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="bare_dag_main",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "dag_application_reference_deployable" in failed_checks


def test_pyspark_must_deduplicate_by_latest_order_ts(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pyspark_job = bundle.pyspark_job.replace(
                "    return clean.dropDuplicates()",
                "    return clean.dropDuplicates(subset=['order_id'])",
            )
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="bad_pyspark_dedup",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "pyspark_latest_record_deduplication" in failed_checks


def test_generated_tests_must_cover_production_edge_cases(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pytest_tests = """
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pyspark"))
from customer_orders_migration_job import apply_quality_rules

def test_generated_job_exports_quality_function() -> None:
    assert callable(apply_quality_rules)
"""
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="weak_generated_tests",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "tests_cover_production_edge_cases" in failed_checks


def test_generated_tests_must_use_file_relative_import_path(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pytest_tests = bundle.pytest_tests.replace("Path(__file__).resolve().parents[1]", "Path('..')")
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="bad_test_relative_import",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "tests_import_path_file_relative" in failed_checks


def test_pyspark_must_not_use_column_fillna(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pyspark_job = bundle.pyspark_job.replace(
                'return clean.dropDuplicates()',
                'clean = clean.withColumn("discount_amount", F.col("discount_amount").fillna(F.lit(0)))\n    return clean.dropDuplicates()',
            )
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="bad_column_fillna",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "pyspark_no_column_fillna" in failed_checks


def test_generated_tests_must_use_spark_compatible_typed_fixtures(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pytest_tests = """
from __future__ import annotations
import decimal
import sys
from pathlib import Path
import pytest
from pyspark.sql import SparkSession
from pyspark.sql.types import DecimalType, StringType, StructField, StructType, TimestampType
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pyspark"))
from customer_orders_migration_job import apply_transformations

@pytest.fixture(scope="module")
def spark():
    session = SparkSession.builder.master("local[1]").appName("typed-fixture-test").getOrCreate()
    yield session
    session.stop()

def test_apply_transformations(spark):
    schema = StructType([
        StructField("order_id", StringType(), True),
        StructField("customer_id", StringType(), True),
        StructField("order_ts", TimestampType(), True),
        StructField("status_code", StringType(), True),
        StructField("gross_amount", DecimalType(18, 2), True),
        StructField("discount_amount", DecimalType(18, 2), True),
    ])
    orders_df = spark.createDataFrame([
        ("A001", "C001", "2026-06-01T03:00:00", "COMPLETE", decimal.Decimal("100.00"), decimal.Decimal("5.00")),
        ("A001", "C001", "2026-06-01T02:00:00", "SHIPPED", decimal.Decimal("120.00"), decimal.Decimal("0.00")),
        ("A002", "C002", "2026-06-01T04:00:00", "CANCELLED", decimal.Decimal("80.00"), decimal.Decimal("0.00")),
        (None, "C003", "2026-06-01T05:00:00", "COMPLETE", decimal.Decimal("50.00"), decimal.Decimal("0.00")),
        ("A004", "C004", "2026-06-01T06:00:00", "COMPLETE", decimal.Decimal("50.00"), decimal.Decimal("75.00")),
    ], schema=schema)
    result_df = apply_transformations(orders_df)
    expected_data = [{"order_id": "A001"}]
    assert result_df.count() >= 0
"""
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="bad_typed_test_fixtures",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "tests_use_spark_compatible_typed_fixtures" in failed_checks


def test_repair_prompt_gives_exact_contract_instructions_for_repeated_failures() -> None:
    payload = _mock_payload()
    contract = BuildContract(
        run_id="repair_prompt_contract",
        pipeline_id=payload["pipeline_id"],
        pipeline_name=payload["pipeline_name"],
        dag_id="customer_orders_migration_dag",
        pyspark_job_file="customer_orders_migration_job.py",
        dag_file="customer_orders_migration_dag.py",
        test_file="test_customer_orders_migration_transformations.py",
        terraform_files=["main.tf", "variables.tf"],
        output_root="output",
        schedule="@daily",
        retries=2,
        target_stack=payload["target_stack"],
        source=payload["source"],
        target=payload["target"],
        transformations=payload["transformations"],
        quality_rules=payload["quality_rules"],
        infrastructure=payload["infrastructure"],
        sample_data=payload["sample_data"],
        llm_config=LLMConfig(enabled=True, provider="openai", model="test-model"),
    )
    bundle = build_template_bundle(contract)
    results = [
        ValidationResult(
            check_name="pyspark_required_functions",
            status="FAIL",
            message="PySpark job must define build_spark, apply_transformations, apply_quality_rules, and main",
            path="output/pyspark/customer_orders_migration_job.py",
        ),
        ValidationResult(
            check_name="pyspark_quality_rules",
            status="FAIL",
            message="PySpark job must enforce order_id not null and net_amount >= 0",
            path="output/pyspark/customer_orders_migration_job.py",
        ),
        ValidationResult(
            check_name="pyspark_runtime_hardening",
            status="FAIL",
            message="PySpark job must include schemas and runtime hardening",
            path="output/pyspark/customer_orders_migration_job.py",
        ),
        ValidationResult(
            check_name="tests_cover_business_rules",
            status="FAIL",
            message="Tests must cover status filtering, net_amount derivation, and order_id quality rule",
            path="output/tests/test_customer_orders_migration_transformations.py",
        ),
        ValidationResult(
            check_name="tests_cover_production_edge_cases",
            status="FAIL",
            message="Tests must assert exact production edge cases",
            path="output/tests/test_customer_orders_migration_transformations.py",
        ),
    ]

    prompt = _build_repair_prompt(
        contract=contract,
        current_bundle=bundle,
        validation_results=results,
        repair_plan={
            "attempt": 3,
            "target_artifacts": ["pyspark_job", "pytest_tests"],
            "failed_checks": [result.check_name for result in results],
        },
    )

    assert "def apply_quality_rules" in prompt
    assert "Do not remove or rename any of these functions" in prompt
    assert "main must call apply_quality_rules(apply_transformations(...))" in prompt
    assert "ensure apply_quality_rules filters F.col('order_id').isNotNull()" in prompt
    assert "define explicit *_SCHEMA constants" in prompt
    assert "spark.read.schema(SCHEMA).parquet" in prompt
    assert "Tests must import both apply_transformations and apply_quality_rules" in prompt
    assert "Do not rely only on subtract(expected_df), counts, result_df.schema, or positional tuples" in prompt
    assert "Path-specific repair checklist" in prompt
    assert "test_customer_orders_migration_transformations.py" in prompt
    assert "duplicate order_id with later order_ts" in prompt


def test_optional_llm_coverage_audit_disabled_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = _mock_payload()
    output_dir = tmp_path / "output"
    pyspark_path = output_dir / "pyspark" / "customer_orders_migration_job.py"
    pyspark_path.parent.mkdir(parents=True)
    pyspark_path.write_text("def main(): pass\n", encoding="utf-8")
    contract = BuildContract(
        run_id="coverage_audit_default",
        pipeline_id=payload["pipeline_id"],
        pipeline_name=payload["pipeline_name"],
        dag_id="customer_orders_migration_dag",
        pyspark_job_file="customer_orders_migration_job.py",
        dag_file="customer_orders_migration_dag.py",
        test_file="test_customer_orders_migration_transformations.py",
        terraform_files=["main.tf", "variables.tf"],
        output_root=output_dir.as_posix(),
        schedule="@daily",
        retries=2,
        target_stack=payload["target_stack"],
        source=payload["source"],
        target=payload["target"],
        transformations=payload["transformations"],
        quality_rules=payload["quality_rules"],
        infrastructure=payload["infrastructure"],
        sample_data=payload["sample_data"],
        llm_config=LLMConfig(enabled=True, provider="openai", model="test-model"),
    )

    class UnexpectedAuditor:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def audit(self, *args, **kwargs) -> list[ValidationResult]:
            raise AssertionError("coverage auditor should be skipped by default")

    monkeypatch.setenv("AGENT5_LLM_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("AGENT5_LLM_COVERAGE_AUDIT_ENABLED", raising=False)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactCoverageAuditor", UnexpectedAuditor)

    results = agent5_graph._llm_artifact_coverage_results(
        contract,
        output_dir,
        [ArtifactRef(artifact_type="pyspark_job", path=pyspark_path.as_posix())],
    )

    assert [result.check_name for result in results] == ["llm_artifact_coverage_audit"]
    assert results[0].status == "PASS"
    assert "disabled" in results[0].message


def test_test_validator_failure_message_names_missing_payment_evidence() -> None:
    message = _test_business_rule_failure_message(
        """
def test_payment_filter_only():
    payments_data = [("P-001", "CAPTURED")]
    assert len(rows) == 1
""",
        {"pipeline_id": "payment_refunds_reconciliation"},
    )

    assert "Missing evidence" in message
    assert "refund_status" in message
    assert "net_settled_amount" in message


def test_validator_accepts_variable_backed_terraform_dataset_and_bucket_names(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.terraform_main = """
terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 5.0"
    }
  }
}
provider "google" {
  project = var.project_id
  region  = var.region
}
resource "google_storage_bucket" "raw" {
  name     = var.raw_bucket_name
  location = var.region
  labels   = { env = var.environment }
  lifecycle_rule {
    action { type = "Delete" }
    condition { age = 365 }
  }
}
resource "google_storage_bucket" "processed" {
  name     = var.processed_bucket_name
  location = var.region
  labels   = { env = var.environment }
  lifecycle_rule {
    action { type = "Delete" }
    condition { age = 365 }
  }
}
resource "google_bigquery_dataset" "curated" {
  dataset_id = var.bigquery_dataset
  location   = var.region
  labels     = { env = var.environment }
}
resource "google_service_account" "dataproc" {
  account_id = "customer-orders-dataproc"
}
resource "google_project_iam_member" "dataproc_worker" {
  project = var.project_id
  role    = "roles/dataproc.worker"
  member  = "serviceAccount:${google_service_account.dataproc.email}"
}
resource "google_dataproc_cluster" "dataproc" {
  name   = "customer-orders-cluster"
  region = var.region
  labels = { env = var.environment }
  cluster_config {
    gce_cluster_config { subnetwork = var.subnetwork }
    worker_config {
      num_instances = 4
      machine_type  = "n2-standard-8"
    }
  }
}
"""
            bundle.terraform_variables = """
variable "environment" { default = "production" }
variable "project_id" {}
variable "region" {}
variable "raw_bucket_name" {}
variable "processed_bucket_name" {}
variable "bigquery_dataset" {}
variable "subnetwork" {}
"""
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    payload = _mock_payload()
    payload["infrastructure"] = {
        "project_id": "demo-data-platform",
        "region": "us-central1",
        "gcs_buckets": {
            "raw": "customer-orders-migration-raw",
            "processed": "customer-orders-migration-processed",
        },
        "bigquery_dataset": "customer_orders_migration_curated",
    }

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(payload).encode("utf-8"),
            )
        ],
        run_id="variable_backed_terraform",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert "terraform_has_bigquery_dataset" not in failed_checks
    assert "terraform_uses_exact_bucket_names" not in failed_checks


def test_validator_accepts_explicit_expected_dict_edge_case_assertions(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pytest_tests = bundle.pytest_tests.replace("expected_rows", "expected")
            bundle.pytest_tests = bundle.pytest_tests.replace("rows ==", "result_dicts ==")
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="expected_dict_edge_cases",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert "tests_cover_production_edge_cases" not in failed_checks


def test_generated_tests_must_define_requested_spark_session_fixture(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pytest_tests = bundle.pytest_tests.replace(
                '@pytest.fixture(scope="session")\ndef spark_session()',
                'def spark_session()',
            )
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="bad_spark_session_fixture",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "tests_define_spark_session_fixture" in failed_checks


def test_terraform_dataproc_cluster_must_use_provider_compatible_nesting(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.terraform_main = bundle.terraform_main.replace(
                """  cluster_config {
    staging_bucket = google_storage_bucket.temp.name
    temp_bucket    = google_storage_bucket.temp.name

    gce_cluster_config {
      subnetwork              = var.subnetwork
      service_account         = google_service_account.dataproc.email
      service_account_scopes  = ["cloud-platform"]
      tags                    = ["agent5", local.pipeline_id, var.environment]
    }

    master_config {
      num_instances = 1
      machine_type  = var.master_machine_type
    }

    worker_config {
      num_instances = var.worker_count
      machine_type  = var.worker_machine_type
    }
  }""",
                """  network = var.subnetwork
  service_account = google_service_account.dataproc.email

  master_config {
    num_instances = 1
    machine_type  = var.master_machine_type
  }

  worker_config {
    num_instances = var.worker_count
    machine_type  = var.worker_machine_type
  }""",
            )
            # force invalid dataproc nesting against the current template shape
            bundle.terraform_main = bundle.terraform_main.replace(
                "  cluster_config {",
                "  network = var.subnetwork\n  service_account = google_service_account.dataproc.email\n\n  cluster_config_disabled {",
                1,
            )
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="bad_dataproc_terraform_shape",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "terraform_dataproc_cluster_valid_shape" in failed_checks


def test_terraform_json_is_normalized_to_native_hcl() -> None:
    terraform_json = json.dumps(
        {
            "terraform": {
                "required_version": ">= 1.5.0",
                "required_providers": {"google": {"source": "hashicorp/google", "version": "~> 5.0"}},
            },
            "variable": {"project_id": {"type": "string"}},
            "resource": [
                {
                    "google_storage_bucket": {
                        "raw": {
                            "name": "retail-ops-raw",
                            "location": "us-central1",
                            "lifecycle_rule": [{"action": {"type": "Delete"}, "condition": {"age": 365}}],
                        }
                    }
                }
            ],
        }
    )

    hcl = _terraform_json_to_hcl_if_needed(terraform_json)

    assert _terraform_is_native_hcl(hcl)
    assert 'terraform {' in hcl
    assert 'variable "project_id"' in hcl
    assert 'resource "google_storage_bucket" "raw"' in hcl
    assert "lifecycle_rule {" in hcl


def test_generated_tests_must_execute_quality_rules_for_quality_assertions(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pytest_tests = bundle.pytest_tests.replace(
                "final_df = job.apply_quality_rules(transformed)",
                "final_df = transformed",
            )
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(_mock_payload()).encode("utf-8"),
            )
        ],
        run_id="tests_skip_quality_rules",
    )

    report = json.loads(Path(result.validation_report_ref).read_text(encoding="utf-8"))
    failed_checks = {item["check_name"] for item in report["results"] if item["status"] == "FAIL"}
    assert result.quality_gate == "FAIL"
    assert "tests_execute_quality_rules" in failed_checks


def test_multi_pipeline_bundle_writes_one_job_dag_and_test_per_pipeline(tmp_path: Path, monkeypatch) -> None:
    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            bundle = build_template_bundle(contract)
            bundle.pyspark_jobs = {
                "alpha_pipeline_job.py": bundle.pyspark_job.replace("customer_orders_migration", "alpha_pipeline"),
                "beta_pipeline_job.py": bundle.pyspark_job.replace("customer_orders_migration", "beta_pipeline"),
            }
            bundle.airflow_dags = {
                "alpha_pipeline_dag.py": bundle.airflow_dag.replace("customer_orders_migration", "alpha_pipeline").replace(contract.pyspark_job_file, "alpha_pipeline_job.py"),
                "beta_pipeline_dag.py": bundle.airflow_dag.replace("customer_orders_migration", "beta_pipeline").replace(contract.pyspark_job_file, "beta_pipeline_job.py"),
            }
            bundle.pytest_files = {
                "test_alpha_pipeline_transformations.py": bundle.pytest_tests.replace("customer_orders_migration_job", "alpha_pipeline_job"),
                "test_beta_pipeline_transformations.py": bundle.pytest_tests.replace("customer_orders_migration_job", "beta_pipeline_job"),
            }
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    payload = _mock_payload()
    payload["pipeline_id"] = "multi_portfolio"
    payload["pipeline_name"] = "Multi Portfolio"
    payload["pipelines"] = [
        {"pipeline_id": "alpha_pipeline", "pipeline_name": "Alpha Pipeline"},
        {"pipeline_id": "beta_pipeline", "pipeline_name": "Beta Pipeline"},
    ]

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent5_mock_input.json",
                content=json.dumps(payload).encode("utf-8"),
            )
        ],
        run_id="multi_pipeline_artifacts",
    )

    output_root = Path(result.output_root)
    assert (output_root / "pyspark" / "alpha_pipeline_job.py").is_file()
    assert (output_root / "pyspark" / "beta_pipeline_job.py").is_file()
    assert (output_root / "dags" / "alpha_pipeline_dag.py").is_file()
    assert (output_root / "dags" / "beta_pipeline_dag.py").is_file()
    assert (output_root / "tests" / "test_alpha_pipeline_transformations.py").is_file()
    assert (output_root / "tests" / "test_beta_pipeline_transformations.py").is_file()
    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    assert manifest["build_contract"]["pipelines"][0]["pipeline_id"] == "alpha_pipeline"
    assert len([artifact for artifact in manifest["artifacts"] if artifact["artifact_type"] == "pyspark_job"]) == 2


def test_pipeline_list_is_recovered_from_upstream_json_documents(tmp_path: Path, monkeypatch) -> None:
    class FakeInputSynthesizer:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def synthesize(self, documents: list[SourceDocument]) -> Agent5InputBundle:
            payload = _mock_payload()
            payload["pipeline_id"] = "json_portfolio"
            payload["pipeline_name"] = "JSON Portfolio"
            return Agent5InputBundle.model_validate(payload)

    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            assert [pipeline["pipeline_id"] for pipeline in contract.pipelines] == ["alpha_pipeline", "beta_pipeline"]
            bundle = build_template_bundle(contract)
            bundle.pyspark_jobs = {
                "alpha_pipeline_job.py": bundle.pyspark_job,
                "beta_pipeline_job.py": bundle.pyspark_job,
            }
            bundle.airflow_dags = {
                "alpha_pipeline_dag.py": bundle.airflow_dag.replace(contract.pyspark_job_file, "alpha_pipeline_job.py"),
                "beta_pipeline_dag.py": bundle.airflow_dag.replace(contract.pyspark_job_file, "beta_pipeline_job.py"),
            }
            bundle.pytest_files = {
                "test_alpha_pipeline_transformations.py": bundle.pytest_tests,
                "test_beta_pipeline_transformations.py": bundle.pytest_tests,
            }
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIInputSynthesizer", FakeInputSynthesizer)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    upstream_payload = {
        "document_type": "agent2_technical_specification",
        "pipelines": [
            {"pipeline_id": "alpha_pipeline", "pipeline_name": "Alpha Pipeline"},
            {"pipeline_id": "beta_pipeline", "pipeline_name": "Beta Pipeline"},
        ],
    }

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent2_technical_spec.json",
                content=json.dumps(upstream_payload).encode("utf-8"),
            )
        ],
        run_id="json_doc_pipeline_recovery",
    )

    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    assert [pipeline["pipeline_id"] for pipeline in manifest["build_contract"]["pipelines"]] == [
        "alpha_pipeline",
        "beta_pipeline",
    ]


def test_upstream_json_documents_are_not_treated_as_direct_agent5_bundle(tmp_path: Path, monkeypatch) -> None:
    class FakeInputSynthesizer:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def synthesize(self, documents: list[SourceDocument]) -> Agent5InputBundle:
            assert documents[0].filename == "agent2_technical_spec.json"
            payload = _mock_payload()
            payload["pipeline_id"] = "json_doc_synthesized"
            payload["orchestration"] = {"schedule": None, "retries": None}
            return Agent5InputBundle.model_validate(payload)

    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            return build_template_bundle(contract)

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIInputSynthesizer", FakeInputSynthesizer)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    upstream_doc = {
        "document_id": "agent2_technical_spec_v2",
        "document_type": "agent2_technical_specification",
        "pipelines": [{"pipeline_id": "alpha_pipeline"}],
    }

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="agent2_technical_spec.json",
                content=json.dumps(upstream_doc).encode("utf-8"),
            )
        ],
        run_id="upstream_json_doc_synthesis",
    )

    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    assert manifest["build_contract"]["pipeline_id"] == "json_doc_synthesized"
    assert manifest["build_contract"]["schedule"] == "@daily"
    assert manifest["build_contract"]["retries"] == 2


def test_invalid_input_schema_returns_validation_error() -> None:
    client = TestClient(app)
    response = client.post(
        "/agent5/generate",
        files=[("files", ("bad.json", b'{"pipeline_id": ""}', "application/json"))],
        data={"run_id": "bad_schema"},
    )

    assert response.status_code == 400
    assert "No valid Agent 5 input bundle found" in response.json()["detail"]


def _fixed_structure_technical_spec() -> dict:
    return {
        "artifact_type": "agent_2_technical_spec",
        "pipeline_id": "etl-repo-005",
        "pipeline_technical_mapping": [
            {
                "pipeline_id": "etl-repo-005",
                "target_jobs": [
                    {
                        "job_id": "wf_m_q1",
                        "source_job_name": "wf_m_q1",
                        "source_type": "informatica_workflow",
                        "target_component": "q1_balance_by_gender",
                        "target_outputs": ["Q1"],
                        "implementation_note": "Implement Q1 balance-by-gender aggregation.",
                    },
                    {
                        "job_id": "wf_m_q2",
                        "source_job_name": "wf_m_q2",
                        "source_type": "informatica_workflow",
                        "target_component": "q2_active_member_by_gender",
                        "target_outputs": ["Q2"],
                        "implementation_note": "Implement Q2 active-member count by gender.",
                    },
                    {
                        "job_id": "wf_m_q3",
                        "source_job_name": "wf_m_q3",
                        "source_type": "informatica_workflow",
                        "target_component": "age_band_segmentation",
                        "target_outputs": ["AGE_GROUPPING_BETWEEN_18_30"],
                        "implementation_note": "Implement age-band routing outputs.",
                    },
                    {
                        "job_id": "wf_m_q4",
                        "source_job_name": "wf_m_q4",
                        "source_type": "informatica_workflow",
                        "target_component": "positive_balance_sequence",
                        "target_outputs": ["SRTTRANS"],
                        "implementation_note": "Implement positive-balance filtering and ordering.",
                    },
                    {
                        "job_id": "wf_m_q5",
                        "source_job_name": "wf_m_q5",
                        "source_type": "informatica_workflow",
                        "target_component": "ranked_customer_records",
                        "target_outputs": ["RNKTRANS"],
                        "implementation_note": "Implement deterministic ranked customer records.",
                    },
                    {
                        "job_id": "wf_m_q6",
                        "source_job_name": "wf_m_q6",
                        "source_type": "informatica_workflow",
                        "target_component": "credit_score_summary",
                        "target_outputs": ["AGGTRANS"],
                        "implementation_note": "Implement min and max CreditScore summary.",
                    },
                ],
            }
        ],
        "transformation_logic": [
            {"pseudocode": "OUTPUT_TABLES = [q1]\nGROUP rows BY Gender COMPUTE sum(Balance)"},
            {
                "pseudocode": (
                    "OUTPUT_TABLES = [q2]\n"
                    "JOIN Churn_Modelling3 WITH Churn_Modelling2 ON CustomerId1 = CustomerId\n"
                    "GROUP rows BY Gender COMPUTE sum(IsActiveMember)"
                )
            },
            {"pseudocode": "OUTPUT_TABLES = [aggtrans]\nCOMPUTE min(CreditScore), max(CreditScore)"},
        ],
        "schema_definitions": [{"table": "Churn_Modelling2"}, {"table": "Churn_Modelling3"}],
        "source_inventory": [{"name": "Churn_Modelling2"}, {"name": "Churn_Modelling3"}],
        "known_data_quality_issues": [
            {
                "id": "DQ-001",
                "location": "Churn_Modelling3",
                "description": 'Flat-file ingestion is configured with a null marker of "*".',
                "recommendation": "Preserve parser null handling.",
                "severity": "Medium",
            },
            {
                "id": "DQ-002",
                "location": "Churn_Modelling2",
                "description": 'Flat-file ingestion is configured with a null marker of "*".',
                "recommendation": "Preserve parser null handling.",
                "severity": "Medium",
            },
            {
                "id": "DQ-008",
                "location": "Churn_Modelling3",
                "description": "Flat-file ingestion skips 1 row before processing.",
                "recommendation": "Preserve source header skipping.",
                "severity": "Medium",
            },
            {
                "id": "DQ-009",
                "location": "Churn_Modelling2",
                "description": "Flat-file ingestion skips 1 row before processing.",
                "recommendation": "Preserve source header skipping.",
                "severity": "Medium",
            },
            {
                "id": "DQ-044",
                "location": "Q2.Active_Count",
                "description": "Column datatype metadata indicates int(10,0).",
                "recommendation": "Preserve target integer count semantics.",
                "severity": "Low",
            },
            {
                "id": "DQ-045",
                "location": "Q2.Gender",
                "description": "Column datatype metadata indicates string(10,0).",
                "recommendation": "Preserve target text semantics.",
                "severity": "Low",
            },
            {
                "id": "DQ-080",
                "location": "AGGTRANS.max_score",
                "description": "Column datatype metadata indicates string(10,0).",
                "recommendation": "Preserve target maximum credit-score semantics.",
                "severity": "Low",
            },
            {
                "id": "DQ-081",
                "location": "AGGTRANS.min_score",
                "description": "Column datatype metadata indicates string(10,0).",
                "recommendation": "Preserve target minimum credit-score semantics.",
                "severity": "Low",
            },
            {
                "id": "DQ-019",
                "location": "SRTTRANS.Rank",
                "description": "Column datatype metadata indicates int(10,0).",
                "recommendation": "Preserve deterministic sort/rank output semantics.",
                "severity": "Low",
            },
            {
                "id": "DQ-065",
                "location": "RNKTRANS.RANKINDEX",
                "description": "Column datatype metadata indicates number(10,0).",
                "recommendation": "Preserve rank index output semantics.",
                "severity": "Low",
            },
        ],
    }


def _fixed_structure_functional_spec() -> dict:
    return {
        "artifact_type": "agent_2_functional_spec",
        "pipeline_id": "etl-repo-005",
        "business_capabilities": [
            {
                "name": "Balance total by gender",
                "source_outputs": ["Q1"],
                "acceptance_criteria": ["Target output produces total Balance grouped by Gender."],
            },
            {
                "name": "Active-member count by gender",
                "source_outputs": ["Q2"],
                "acceptance_criteria": ["Target output produces active-member counts grouped by Gender."],
            },
            {
                "name": "Credit score summary values",
                "source_outputs": ["AGGTRANS"],
                "acceptance_criteria": ["Target output produces highest and lowest CreditScore summary values."],
            },
        ],
        "global_acceptance_criteria": ["Customer records must be matched using CustomerId1 as CustomerId."],
    }


def _fixed_structure_migration_plan() -> str:
    return """# Agent 4 Migration Plan Draft

#### Job-level migration actions

- `wf_m_q1` - Balance total by gender:
  - Rebuild the customer matching and aggregation logic for output `Q1`.
- `wf_m_q2` - Active-member count by gender:
  - Rebuild output `Q2` to produce active-member counts grouped by `Gender`.
- `wf_m_q3` - Customer age-band segmentation:
  - Rebuild age-band routing outputs.
- `wf_m_q4` - Positive-balance ordered records:
  - Make `Balance > 0` filtering explicit.
- `wf_m_q5` - Ranked customer records:
  - Define deterministic tie-breaking rules for rank/index generation.
- `wf_m_q6` - Credit score summary:
  - Produce the required highest and lowest credit-score summary values.

### P3: Validation
"""


def _generic_plan_only_migration_plan() -> str:
    return """# Legacy Finance Batch Modernization Plan

## Component Inventory

| Component | Source Inputs | Target Output | Transformation Logic | Data Quality |
| --- | --- | --- | --- | --- |
| customer_extract | CUSTOMER_MASTER, CUSTOMER_STATUS | curated_customer | Standardize customer identifiers, filter inactive source rows, and publish one current customer row per customer_id. | Reject rows with missing customer_id or invalid status. |
| account_summary | ACCOUNT_MASTER, ACCOUNT_TXN | account_balance_summary | Join accounts to transactions and aggregate debit and credit amounts by account_id. | Deduplicate transaction sequence values before aggregation. |

## Migration Actions

### Component: customer_extract
- Preserve customer_id, customer_name, status_code, and effective_date semantics.
- Output: curated_customer

### Component: account_summary
- Preserve account_id grouping and deterministic balance calculation.
- Output: account_balance_summary
"""


def test_generic_plan_only_freezes_pipeline_inventory() -> None:
    context = agent5_graph._compact_upstream_document(
        "migration_plan.md",
        _generic_plan_only_migration_plan(),
    )
    assert context is not None

    documents = [
        SourceDocument(
            filename="migration_plan.md.agent5_context.json",
            document_type="agent5_extracted_context",
            content=json.dumps(context),
        )
    ]
    pipelines = agent5_graph._extract_fixed_structure_pipelines(
        documents,
        "legacy_finance_batch_modernization_plan",
        "@daily",
        2,
    )

    assert [pipeline["pipeline_id"] for pipeline in pipelines] == ["customer_extract", "account_summary"]
    assert pipelines[0]["source_type"] == "legacy_migration_component"
    assert pipelines[0]["target_outputs"] == ["curated_customer"]
    assert pipelines[1]["target_outputs"] == ["account_balance_summary"]


def test_generic_plan_only_input_generates_one_artifact_set_per_pipeline(tmp_path: Path) -> None:
    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="migration_plan.md",
                content=_generic_plan_only_migration_plan().encode("utf-8"),
            )
        ],
        run_id="generic_plan_only",
    )

    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    output_root = Path(result.output_root)

    assert result.quality_gate == "PASS"
    assert result.recommended_action == "ACCEPTABLE_FOR_REVIEW"
    assert [pipeline["pipeline_id"] for pipeline in manifest["build_contract"]["pipelines"]] == [
        "customer_extract",
        "account_summary",
    ]
    assert (output_root / "pyspark" / "customer_extract_job.py").is_file()
    assert (output_root / "pyspark" / "account_summary_job.py").is_file()
    assert (output_root / "dags" / "customer_extract_dag.py").is_file()
    assert (output_root / "tests" / "test_account_summary_transformations.py").is_file()


def test_portfolio_build_context_freezes_distinct_child_pipeline_ids() -> None:
    build_spec = {
        "build_spec_version": "1.0",
        "implementation_units": [
            {
                "pipeline_id": "legacy-portfolio-001",
                "source_jobs": ["BATCH-A"],
                "description": "Implement first migrated batch component.",
                "outputs": ["curated_batch_a"],
                "target_components": ["batch_a_component"],
                "source_files": ["batch_a.src"],
                "schema_refs": ["batch_a_schema"],
                "acceptance_criteria": ["Reject invalid records and preserve fixed field lengths."],
            },
            {
                "pipeline_id": "legacy-portfolio-001",
                "source_jobs": ["BATCH-B"],
                "description": "Implement second migrated batch component.",
                "outputs": ["curated_batch_b"],
                "target_components": ["batch_b_component"],
                "source_files": ["batch_b.src"],
                "schema_refs": ["batch_b_schema"],
                "acceptance_criteria": ["Publish auditable reconciliation records."],
            },
        ],
    }
    blueprint = {
        "job_phase_assignments": [
            {
                "pipeline_id": "legacy-portfolio-001",
                "job_id": "BATCH-A",
                "job_name": "BATCH-A",
                "job_type": "batch_program",
                "rationale": "Move early because it has no downstream blocker.",
            },
            {
                "pipeline_id": "legacy-portfolio-001",
                "job_id": "BATCH-B",
                "job_name": "BATCH-B",
                "job_type": "batch_program",
                "rationale": "Move after BATCH-A.",
            },
        ]
    }
    contexts = [
        agent5_graph._compact_upstream_document("build_spec.json", json.dumps(build_spec)),
        agent5_graph._compact_upstream_document("migration_blueprint.json", json.dumps(blueprint)),
    ]
    documents = [
        SourceDocument(
            filename=f"context_{index}.json",
            document_type="agent5_extracted_context",
            content=json.dumps(context),
        )
        for index, context in enumerate(contexts)
        if context is not None
    ]

    pipelines = agent5_graph._extract_fixed_structure_pipelines(
        documents,
        "legacy_portfolio_001",
        "@daily",
        2,
    )

    assert [pipeline["pipeline_id"] for pipeline in pipelines] == ["batch_a", "batch_b"]
    assert pipelines[0]["source_job_name"] == "BATCH-A"
    assert pipelines[0]["target_outputs"] == ["curated_batch_a"]
    assert pipelines[0]["acceptance_criteria"] == ["Reject invalid records and preserve fixed field lengths."]
    assert pipelines[0]["migration_actions"] == ["Move early because it has no downstream blocker."]


def test_generation_completion_expands_collapsed_multi_pipeline_bundle(tmp_path: Path) -> None:
    payload = _mock_payload()
    contract = BuildContract(
        run_id="collapsed_bundle",
        pipeline_id="legacy_portfolio_001",
        pipeline_name="Legacy Portfolio 001",
        dag_id="legacy_portfolio_001_dag",
        pyspark_job_file="legacy_portfolio_001_job.py",
        dag_file="legacy_portfolio_001_dag.py",
        test_file="test_legacy_portfolio_001_transformations.py",
        terraform_files=["main.tf", "variables.tf"],
        output_root=(tmp_path / "output").as_posix(),
        schedule="@daily",
        retries=2,
        target_stack=payload["target_stack"],
        source=payload["source"],
        target=payload["target"],
        transformations=[],
        quality_rules=[],
        infrastructure={"region": "US"},
        sample_data=[],
        pipelines=[
            {"pipeline_id": "batch_a", "target_outputs": ["curated_batch_a"], "migration_ir": {}},
            {"pipeline_id": "batch_b", "target_outputs": ["curated_batch_b"], "migration_ir": {}},
        ],
        llm_config=LLMConfig(enabled=True, provider="openai", model="fake"),
    )
    paths = RunPaths(
        run_root=tmp_path,
        input_dir=tmp_path / "input",
        output_dir=tmp_path / "output",
        dags_dir=tmp_path / "output" / "dags",
        docs_json_dir=tmp_path / "output" / "docs" / "json",
        docs_readme_dir=tmp_path / "output" / "docs" / "readme",
        manifest_dir=tmp_path / "output" / "manifest",
        pyspark_dir=tmp_path / "output" / "pyspark",
        terraform_dir=tmp_path / "output" / "terraform",
        tests_dir=tmp_path / "output" / "tests",
    )
    collapsed = GeneratedArtifactBundle(
        pyspark_job="def main(): pass\n",
        airflow_dag="DAG_ID = 'thin'\n",
        terraform_main='provider "google" {}\n',
        terraform_variables='variable "project_id" { type = string }\n',
        pytest_tests="def test_thin(): assert True\n",
        developer_notes="Thin collapsed model output.",
    )

    artifacts = generate_all_artifacts(contract, paths, collapsed)

    assert len([artifact for artifact in artifacts if artifact.artifact_type == "pyspark_job"]) == 2
    assert len([artifact for artifact in artifacts if artifact.artifact_type == "airflow_dag"]) == 2
    assert len([artifact for artifact in artifacts if artifact.artifact_type == "pytest_scaffold"]) == 2
    assert (paths.pyspark_dir / "batch_a_job.py").is_file()
    assert (paths.dags_dir / "batch_b_dag.py").is_file()
    assert (paths.tests_dir / "test_batch_a_transformations.py").is_file()
    assert 'format("bigquery")' in (paths.pyspark_dir / "batch_a_job.py").read_text(encoding="utf-8")
    assert 'importlib.import_module("batch_a_job")' in (
        paths.tests_dir / "test_batch_a_transformations.py"
    ).read_text(encoding="utf-8")


def test_multi_pipeline_generated_ir_labels_are_artifact_safe(tmp_path: Path) -> None:
    payload = _mock_payload()
    sensitive_label = "Secret-handling configuration placeholders"
    contract = BuildContract(
        run_id="multi_pipeline_artifact_safe_labels",
        pipeline_id="legacy_security",
        pipeline_name="Legacy Security",
        dag_id="legacy_security_dag",
        pyspark_job_file="legacy_security_job.py",
        dag_file="legacy_security_dag.py",
        test_file="test_legacy_security_transformations.py",
        terraform_files=["main.tf", "variables.tf"],
        output_root=(tmp_path / "output").as_posix(),
        schedule="@daily",
        retries=2,
        target_stack=payload["target_stack"],
        source=payload["source"],
        target=payload["target"],
        transformations=[],
        quality_rules=[],
        infrastructure={"region": "US"},
        sample_data=[],
        pipelines=[
            {
                "pipeline_id": "spswd01p",
                "target_outputs": [sensitive_label],
                "migration_ir": {
                    "ir_version": "migration_ir.v1",
                    "sources": [
                        {
                            "source": sensitive_label,
                            "format": "csv",
                            "columns": [{"name": "CUST_ID", "type": "string"}],
                        }
                    ],
                    "targets": [
                        {
                            "name": sensitive_label,
                            "columns": [{"name": "CUST_ID", "type": "string"}],
                        }
                    ],
                    "operations": [
                        {"type": "read", "source": sensitive_label, "format": "csv"},
                        {"type": "write", "target": sensitive_label},
                    ],
                },
            },
            {"pipeline_id": "driver2", "target_outputs": ["driver2_curated"], "migration_ir": {}},
        ],
        llm_config=LLMConfig(enabled=False, provider="template", model="template"),
    )
    paths = RunPaths(
        run_root=tmp_path,
        input_dir=tmp_path / "input",
        output_dir=tmp_path / "output",
        dags_dir=tmp_path / "output" / "dags",
        docs_json_dir=tmp_path / "output" / "docs" / "json",
        docs_readme_dir=tmp_path / "output" / "docs" / "readme",
        manifest_dir=tmp_path / "output" / "manifest",
        pyspark_dir=tmp_path / "output" / "pyspark",
        terraform_dir=tmp_path / "output" / "terraform",
        tests_dir=tmp_path / "output" / "tests",
    )

    artifacts = generate_all_artifacts(contract, paths, build_template_bundle(contract))
    spswd_job = (paths.pyspark_dir / "spswd01p_job.py").read_text(encoding="utf-8")
    results = validate_generated_artifacts(contract, paths.output_dir, artifacts)
    placeholder_failures = [
        result
        for result in results
        if result.check_name == "generated_artifacts_no_placeholders" and result.status == "FAIL"
    ]

    assert "placeholders" not in spswd_job.lower()
    assert "non-concrete values" in spswd_job
    assert placeholder_failures == []


def test_fixed_structure_target_jobs_freeze_one_pipeline_per_job() -> None:
    documents = [
        SourceDocument(
            filename="technical_spec_v3.json",
            document_type="technical_specification",
            content=json.dumps(_fixed_structure_technical_spec()),
        ),
        SourceDocument(
            filename="functional_spec_v3.json",
            document_type="functional_specification",
            content=json.dumps(_fixed_structure_functional_spec()),
        ),
        SourceDocument(
            filename="migration_plan.md.agent5_context.json",
            document_type="agent5_extracted_context",
            content=json.dumps(
                {
                    "job_level_migration_actions": {
                        "wf_m_q1": ["Rebuild Q1"],
                        "wf_m_q6": ["Produce min and max CreditScore"],
                    }
                }
            ),
        ),
    ]

    pipelines = agent5_graph._extract_fixed_structure_pipelines(
        documents,
        "etl_repo_005",
        "0 3 * * *",
        3,
    )

    assert [pipeline["pipeline_id"] for pipeline in pipelines] == [
        "wf_m_q1",
        "wf_m_q2",
        "wf_m_q3",
        "wf_m_q4",
        "wf_m_q5",
        "wf_m_q6",
    ]
    assert pipelines[0]["pipeline_name"] == "Balance total by gender"
    assert pipelines[0]["acceptance_criteria"] == ["Target output produces total Balance grouped by Gender."]
    assert pipelines[0]["migration_actions"] == ["Rebuild Q1"]


def test_fixed_structure_overrides_incomplete_llm_pipeline_list(tmp_path: Path, monkeypatch) -> None:
    class FakeInputSynthesizer:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def synthesize(self, documents: list[SourceDocument]) -> Agent5InputBundle:
            payload = _mock_payload()
            payload["pipeline_id"] = "etl_repo_005"
            payload["pipeline_name"] = "ETL Repo 005"
            payload["pipelines"] = [{"pipeline_id": "wf_m_q1"}, {"pipeline_id": "wf_m_q2"}]
            bundle = Agent5InputBundle.model_validate(payload)
            bundle.upstream_documents = documents
            return bundle

    class FakeArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            assert [pipeline["pipeline_id"] for pipeline in contract.pipelines] == [
                "wf_m_q1",
                "wf_m_q2",
                "wf_m_q3",
                "wf_m_q4",
                "wf_m_q5",
                "wf_m_q6",
            ]
            bundle = build_template_bundle(contract)
            bundle.pyspark_jobs = {f"{pipeline['pipeline_id']}_job.py": bundle.pyspark_job for pipeline in contract.pipelines}
            bundle.airflow_dags = {
                f"{pipeline['pipeline_id']}_dag.py": bundle.airflow_dag.replace(
                    contract.pyspark_job_file,
                    f"{pipeline['pipeline_id']}_job.py",
                )
                for pipeline in contract.pipelines
            }
            bundle.pytest_files = {
                f"test_{pipeline['pipeline_id']}_transformations.py": bundle.pytest_tests
                for pipeline in contract.pipelines
            }
            return bundle

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIInputSynthesizer", FakeInputSynthesizer)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", FakeArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="technical_spec_v3.json",
                content=json.dumps(_fixed_structure_technical_spec()).encode("utf-8"),
            ),
            UploadedMockFile(
                filename="functional_spec_v3.json",
                content=json.dumps(_fixed_structure_functional_spec()).encode("utf-8"),
            ),
            UploadedMockFile(
                filename="migration_plan_draft.md",
                content=_fixed_structure_migration_plan().encode("utf-8"),
            ),
        ],
        run_id="fixed_structure_pipeline_freeze",
    )

    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    output_root = Path(result.output_root)
    assert [pipeline["pipeline_id"] for pipeline in manifest["build_contract"]["pipelines"]] == [
        "wf_m_q1",
        "wf_m_q2",
        "wf_m_q3",
        "wf_m_q4",
        "wf_m_q5",
        "wf_m_q6",
    ]
    assert {item["pipeline_id"] for item in manifest["pipeline_status"]} == {
        "wf_m_q1",
        "wf_m_q2",
        "wf_m_q3",
        "wf_m_q4",
        "wf_m_q5",
        "wf_m_q6",
    }
    status_by_pipeline = {item["pipeline_id"]: item["status"] for item in manifest["pipeline_status"]}
    assert {status_by_pipeline[pipeline_id] for pipeline_id in ["wf_m_q1", "wf_m_q2", "wf_m_q3", "wf_m_q4", "wf_m_q5", "wf_m_q6"]} == {"PUBLISHED"}
    assert not (output_root / "docs" / "json" / "review_queue.json").exists()
    assert (output_root / "pyspark" / "wf_m_q6_job.py").is_file()
    assert (output_root / "dags" / "wf_m_q6_dag.py").is_file()
    assert (output_root / "tests" / "test_wf_m_q6_transformations.py").is_file()
    assert (output_root / "docs" / "json" / "agent2_contract_audit.json").is_file()


def test_fixed_structure_pipeline_contracts_drop_run_id_prefixed_duplicates() -> None:
    documents = [
        SourceDocument(
            filename="technical_spec_v3.json",
            content=json.dumps(_fixed_structure_technical_spec()),
            document_type="json",
        )
    ]
    prefixed_existing = [
        {"pipeline_id": "etl_repo_005_e2e__wf_m_q1", "target_outputs": ["Q1"], "implementation_note": "prefixed duplicate"},
        {"pipeline_id": "wf_m_q1", "target_outputs": ["Q1"], "implementation_note": "canonical pipeline"},
        {"pipeline_id": "etl_repo_005_e2e__wf_m_q2", "target_outputs": ["Q2"]},
    ]

    pipelines = agent5_graph._pipeline_contracts_from_fixed_structure(
        prefixed_existing,
        documents,
        "etl_repo_005",
        "@daily",
        2,
        {},
    )
    pipeline_ids = [pipeline["pipeline_id"] for pipeline in pipelines]

    assert "etl_repo_005_e2e__wf_m_q1" not in pipeline_ids
    assert "etl_repo_005_e2e__wf_m_q2" not in pipeline_ids
    assert pipeline_ids == ["wf_m_q1", "wf_m_q2", "wf_m_q3", "wf_m_q4", "wf_m_q5", "wf_m_q6"]


def test_fixed_structure_three_upstream_files_do_not_require_llm_input_synthesis(tmp_path: Path) -> None:
    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="technical_spec_v3.json",
                content=json.dumps(_fixed_structure_technical_spec()).encode("utf-8"),
            ),
            UploadedMockFile(
                filename="functional_spec_v3.json",
                content=json.dumps(_fixed_structure_functional_spec()).encode("utf-8"),
            ),
            UploadedMockFile(
                filename="migration_plan_draft.md",
                content=_fixed_structure_migration_plan().encode("utf-8"),
            ),
        ],
        run_id="fixed_structure_without_llm_synthesis",
    )

    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    output_root = Path(result.output_root)

    audit = json.loads((output_root / "docs" / "json" / "agent2_contract_audit.json").read_text(encoding="utf-8"))
    assert result.quality_gate == "PASS"
    assert result.recommended_action == "ACCEPTABLE_FOR_REVIEW"
    assert manifest["build_contract"]["pipeline_id"] == "etl-repo-005"
    assert len(manifest["build_contract"]["pipelines"]) == 6
    status_by_pipeline = {item["pipeline_id"]: item["status"] for item in manifest["pipeline_status"]}
    assert {status_by_pipeline[pipeline_id] for pipeline_id in ["wf_m_q1", "wf_m_q2", "wf_m_q3", "wf_m_q4", "wf_m_q5", "wf_m_q6"]} == {"PUBLISHED"}
    assert not (output_root / "docs" / "json" / "review_queue.json").exists()
    assert (output_root / "pyspark" / "wf_m_q1_job.py").is_file()
    assert (output_root / "dags" / "wf_m_q6_dag.py").is_file()
    assert (output_root / "tests" / "test_wf_m_q3_transformations.py").is_file()
    assert audit["items"]


def test_fixed_structure_completion_hardens_weak_generic_artifacts(tmp_path: Path, monkeypatch) -> None:
    class FakeInputSynthesizer:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def synthesize(self, documents: list[SourceDocument]) -> Agent5InputBundle:
            payload = _mock_payload()
            payload["pipeline_id"] = "etl_repo_005"
            payload["pipeline_name"] = "ETL Repo 005"
            payload["pipelines"] = []
            bundle = Agent5InputBundle.model_validate(payload)
            bundle.upstream_documents = documents
            return bundle

    class WeakArtifactGenerator:
        def __init__(self, model: str | None = None) -> None:
            self.model = model

        def generate(self, contract):
            return GeneratedArtifactBundle(
                pyspark_job="def main(): pass\n",
                airflow_dag="DAG_ID = 'thin'\n",
                terraform_main='provider "google" {}\n',
                terraform_variables='variable "project_id" { type = string }\n',
                pytest_tests="def test_thin(): assert True\n",
                developer_notes="Thin model output.",
                pyspark_jobs={f"{pipeline['pipeline_id']}_job.py": "def main(): pass\n" for pipeline in contract.pipelines},
                airflow_dags={f"{pipeline['pipeline_id']}_dag.py": "DAG_ID = 'thin'\n" for pipeline in contract.pipelines},
                pytest_files={
                    f"test_{pipeline['pipeline_id']}_transformations.py": "def test_thin(): assert True\n"
                    for pipeline in contract.pipelines
                },
            )

        def repair(self, contract, current_bundle, validation_results, repair_plan=None):
            return current_bundle

    monkeypatch.setattr(agent5_graph, "should_use_openai", lambda: True)
    monkeypatch.setattr(agent5_graph, "OpenAIInputSynthesizer", FakeInputSynthesizer)
    monkeypatch.setattr(agent5_graph, "OpenAIArtifactGenerator", WeakArtifactGenerator)

    result = Agent5Runner(output_root=tmp_path).run(
        [
            UploadedMockFile(
                filename="technical_spec_v3.json",
                content=json.dumps(_fixed_structure_technical_spec()).encode("utf-8"),
            ),
            UploadedMockFile(
                filename="functional_spec_v3.json",
                content=json.dumps(_fixed_structure_functional_spec()).encode("utf-8"),
            ),
            UploadedMockFile(
                filename="migration_plan_draft.md",
                content=_fixed_structure_migration_plan().encode("utf-8"),
            ),
        ],
        run_id="fixed_structure_completion",
    )

    output_root = Path(result.output_root)
    manifest = json.loads(Path(result.manifest_ref).read_text(encoding="utf-8"))
    q1_job = (output_root / "pyspark" / "wf_m_q1_job.py").read_text(encoding="utf-8")
    q1_dag = (output_root / "dags" / "wf_m_q1_dag.py").read_text(encoding="utf-8")
    q1_test = (output_root / "tests" / "test_wf_m_q1_transformations.py").read_text(encoding="utf-8")
    terraform_main = (output_root / "terraform" / "main.tf").read_text(encoding="utf-8")

    assert result.quality_gate == "PASS"
    assert len(manifest["build_contract"]["pipelines"]) == 6
    assert 'format("bigquery")' in q1_job
    assert "--bigquery-temp-bucket" in q1_dag
    assert "outputs = job.apply_operations(source_frames)" in q1_test
    assert "final_df = job.apply_quality_rules(transformed)" in q1_test
    assert "google_dataproc_cluster" in terraform_main
    assert not (output_root / "docs" / "json" / "review_queue.json").exists()
    assert (output_root / "docs" / "json" / "agent2_contract_audit.json").is_file()


def test_generic_pipeline_kind_does_not_default_to_customer_orders() -> None:
    generic_pipeline = {
        "pipeline_id": "wf_m_q1",
        "target_outputs": ["Q1"],
        "implementation_note": "Implement balance by gender aggregation.",
    }
    code_with_order_template_tokens = "order_id status_code net_amount gross_amount CANCELLED"

    checks = [
        name
        for name, _passed, _success_message, _failure_message in _pipeline_specific_pyspark_checks(
            "def apply_transformations(df): return df.select('*')\ndef apply_quality_rules(df): return df.filter('x is not null')",
            generic_pipeline,
        )
    ]

    assert _pipeline_kind(generic_pipeline, code_with_order_template_tokens) == "generic"
    assert "pyspark_derives_net_amount" not in checks
    assert "pyspark_filters_status" not in checks


def test_ir_operation_outputs_must_align_to_target_columns() -> None:
    polluted_pipeline = {
        "migration_ir": {
            "targets": [{"name": "RNKTRANS", "columns": [{"name": "RANKINDEX"}, {"name": "RowNumber"}]}],
            "operations": [
                {
                    "type": "aggregate",
                    "group_by": ["Gender"],
                    "metrics": [{"function": "sum", "column": "Balance", "alias": "Sum_Balance"}],
                }
            ],
        }
    }
    aligned_pipeline = {
        "migration_ir": {
            "targets": [{"name": "AGGTRANS", "columns": [{"name": "max_score"}, {"name": "min_score"}]}],
            "operations": [
                {
                    "type": "aggregate",
                    "group_by": [],
                    "metrics": [
                        {"function": "max", "column": "CreditScore", "alias": "max_score"},
                        {"function": "min", "column": "CreditScore", "alias": "min_score"},
                    ],
                }
            ],
        }
    }

    assert _ir_operation_outputs_align_targets(polluted_pipeline) is False
    assert _ir_operation_outputs_align_targets(aligned_pipeline) is True


def test_generation_prompt_marks_build_contract_pipelines_authoritative() -> None:
    payload = _mock_payload()
    contract = BuildContract(
        run_id="fixed_structure_prompt",
        pipeline_id="etl_repo_005",
        pipeline_name="ETL Repo 005",
        dag_id="etl_repo_005_dag",
        pyspark_job_file="etl_repo_005_job.py",
        dag_file="etl_repo_005_dag.py",
        test_file="test_etl_repo_005_transformations.py",
        terraform_files=["main.tf", "variables.tf"],
        output_root="output",
        schedule="0 3 * * *",
        retries=3,
        target_stack=payload["target_stack"],
        source=payload["source"],
        target=payload["target"],
        transformations=payload["transformations"],
        quality_rules=payload["quality_rules"],
        infrastructure=payload["infrastructure"],
        sample_data=payload["sample_data"],
        pipelines=agent5_graph._extract_fixed_structure_pipelines(
            [
                SourceDocument(
                    filename="technical_spec_v3.json",
                    document_type="technical_specification",
                    content=json.dumps(_fixed_structure_technical_spec()),
                ),
                SourceDocument(
                    filename="functional_spec_v3.json",
                    document_type="functional_specification",
                    content=json.dumps(_fixed_structure_functional_spec()),
                ),
            ],
            "etl_repo_005",
            "0 3 * * *",
            3,
        ),
        upstream_documents=[],
        llm_config=LLMConfig(enabled=True, provider="openai", model="test-model"),
    )

    prompt = _build_generation_prompt(contract)

    assert "build_contract.pipelines is authoritative" in prompt
    assert "one PySpark job, one Airflow DAG, and one pytest file" in prompt
    assert '"pipeline_id": "wf_m_q1"' in prompt
    assert '"pipeline_id": "wf_m_q6"' in prompt
