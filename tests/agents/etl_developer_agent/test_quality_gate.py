from __future__ import annotations

from pathlib import Path

from app.Agents.etl_developer_agent.models import ArtifactRef, ValidationResult, ValidationSeverity
from app.Agents.etl_developer_agent.validator import (
    _validate_dag_semantics,
    _validate_expected_files,
    _validate_no_generated_placeholders,
    _validate_python_syntax,
    _validate_terraform_semantics,
    quality_gate,
    validate_manifest_refs,
)
from tests.fixtures.sample_agent5_contracts import sample_build_contract, sample_run_paths
from tests.helpers.filesystem import write_json, write_text


def test_quality_gate_passes_when_all_results_pass() -> None:
    results = [ValidationResult(check_name="ok", status="PASS", message="ok")]

    assert quality_gate(results) == "PASS"


def test_quality_gate_blocks_on_blocking_failures() -> None:
    results = [
        ValidationResult(
            check_name="blocking",
            status="FAIL",
            message="blocking",
            severity=ValidationSeverity.BLOCKING,
        )
    ]

    assert quality_gate(results) == "FAIL"


def test_quality_gate_treats_mvp_test_coverage_failures_as_advisory() -> None:
    results = [ValidationResult(check_name="tests_cover_business_rules", status="FAIL", message="advisory")]

    assert quality_gate(results) == "PASS"


def test_quality_validator_flags_placeholder_values(tmp_path: Path) -> None:
    path = write_text(tmp_path / "pyspark" / "claims_pipeline_job.py", "# TODO replace raw-bucket\n")
    results = _validate_no_generated_placeholders([ArtifactRef(artifact_type="pyspark_job", path=path.as_posix())])

    assert results[0].check_name == "generated_artifacts_no_placeholders"
    assert results[0].status == "FAIL"


def test_quality_validator_flags_invalid_python_import_usage(tmp_path: Path) -> None:
    path = write_text(tmp_path / "pyspark" / "bad_job.py", "def broken(:\n")
    results = _validate_python_syntax([ArtifactRef(artifact_type="pyspark_job", path=path.as_posix())])

    assert results[0].check_name == "python_syntax"
    assert results[0].status == "FAIL"


def test_quality_validator_flags_missing_generated_tests(tmp_path: Path) -> None:
    paths = sample_run_paths(tmp_path)
    contract = sample_build_contract(output_root=paths.output_dir)

    results = _validate_expected_files(contract, paths.output_dir)
    failed = [result for result in results if result.status == "FAIL"]

    assert any(result.path and result.path.endswith("test_claims_pipeline_transformations.py") for result in failed)


def test_quality_validator_checks_manifest_refs(tmp_path: Path) -> None:
    artifact_path = write_text(tmp_path / "output" / "pyspark" / "claims_pipeline_job.py", "# job\n")
    manifest_path = write_json(tmp_path / "output" / "manifest" / "agent5_manifest.json", {"status": "PUBLISHED"})
    missing_artifact = tmp_path / "output" / "dags" / "missing.py"

    results = validate_manifest_refs(
        manifest_path,
        [
            ArtifactRef(artifact_type="pyspark_job", path=artifact_path.as_posix()),
            ArtifactRef(artifact_type="airflow_dag", path=missing_artifact.as_posix()),
        ],
    )

    assert any(result.check_name == "manifest_exists" and result.status == "PASS" for result in results)
    assert any(result.check_name == "manifest_artifact_ref_exists" and result.status == "FAIL" for result in results)


def test_quality_validator_flags_invalid_dag_schedule(tmp_path: Path) -> None:
    contract = sample_build_contract(schedule="0 3 * * *", retries=2)
    dag_path = write_text(
        tmp_path / "dags" / "claims_pipeline_dag.py",
        """
from airflow import DAG
with DAG(
    dag_id="claims_pipeline_dag",
    schedule="@daily",
    default_args={"retries": 2},
):
    pass
PYSPARK_URI = "gs://claims-code/jobs/claims_pipeline_job.py"
""",
    )

    results = _validate_dag_semantics(
        contract,
        dag_path,
        dag_path.read_text(encoding="utf-8"),
        "def main():\n    pass\n",
        [contract.pyspark_job_file],
    )

    failed_checks = {result.check_name for result in results if result.status == "FAIL"}
    assert "dag_schedule_and_retries" in failed_checks


def test_quality_validator_flags_invalid_deployment_config(tmp_path: Path) -> None:
    contract = sample_build_contract()
    terraform_path = write_text(
        tmp_path / "terraform" / "main.tf",
        """
terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source = "hashicorp/google"
    }
  }
}

resource "google_bigquery_dataset" "curated" {
  dataset_id = "claims_curated"
}
""",
    )

    results = _validate_terraform_semantics(
        contract,
        terraform_path,
        terraform_path.read_text(encoding="utf-8"),
    )

    failed_checks = {result.check_name for result in results if result.status == "FAIL"}
    assert "terraform_required_variables" in failed_checks
