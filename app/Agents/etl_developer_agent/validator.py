from __future__ import annotations

import ast
import os
import re
from pathlib import Path

from app.Agents.etl_developer_agent.models import ArtifactRef, BuildContract, ValidationResult


EXPECTED_OUTPUT_DIRS = [
    "dags",
    "docs/json",
    "docs/readme",
    "manifest",
    "pyspark",
    "terraform",
    "tests",
]

FORBIDDEN_PLACEHOLDER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("your_dash_value", re.compile(r"\byour-[A-Za-z0-9_-]+", re.IGNORECASE)),
    ("your_underscore_value", re.compile(r"\byour_[A-Za-z0-9_]+", re.IGNORECASE)),
    ("angle_bracket_project", re.compile(r"<\s*project[^>]*>", re.IGNORECASE)),
    ("angle_bracket_bucket", re.compile(r"<\s*bucket[^>]*>", re.IGNORECASE)),
    ("angle_bracket_region", re.compile(r"<\s*region[^>]*>", re.IGNORECASE)),
    ("angle_bracket_cluster", re.compile(r"<\s*cluster[^>]*>", re.IGNORECASE)),
    ("todo_marker", re.compile(r"\bTODO\b", re.IGNORECASE)),
    ("fixme_marker", re.compile(r"\bFIXME\b", re.IGNORECASE)),
    ("placeholder_word", re.compile(r"\bplaceholders?\b", re.IGNORECASE)),
    ("previous_migration_ir_marker", re.compile(r"previous\s+MIGRATION_IR|MIGRATION_IR\s*=\s*\{\s*#", re.IGNORECASE)),
    ("example_email_or_domain", re.compile(r"\b[A-Z0-9._%+-]+@example\.com\b|\bexample\.com\b", re.IGNORECASE)),
    ("raw_bucket_placeholder", re.compile(r"\braw-bucket\b", re.IGNORECASE)),
    ("processed_bucket_placeholder", re.compile(r"\bprocessed-bucket\b", re.IGNORECASE)),
    ("sample_bucket_placeholder", re.compile(r"\bsample-bucket\b", re.IGNORECASE)),
    ("path_to_placeholder", re.compile(r"/path/to", re.IGNORECASE)),
]

SCANNED_ARTIFACT_TYPES = {
    "pyspark_job",
    "airflow_dag",
    "terraform_main",
    "terraform_variables",
    "pytest_scaffold",
    "developer_notes",
}

GENERIC_SCHEMA_COLUMNS = {"record_id", "value"}
STRUCTURAL_TEST_SMELLS = [
    "count() >= 0",
    "set(outputs).issubset(set(outputs))",
    "any(column in final_df.columns for column in final_df.columns)",
    "expected_rows = len(result_dicts)",
]

MVP_ADVISORY_CHECKS = {
    "tests_cover_business_rules",
    "tests_cover_production_edge_cases",
    "ir_tests_execute_operations",
    "ir_tests_not_structural_only",
    "ir_tests_cover_aggregate_outputs",
    "ir_tests_cover_router_outputs",
    "ir_tests_cover_filter_outputs",
    "ir_tests_cover_rank_outputs",
}


def validate_generated_artifacts(
    contract: BuildContract,
    output_dir: Path,
    artifacts: list[ArtifactRef],
) -> list[ValidationResult]:
    results: list[ValidationResult] = []
    results.extend(_validate_dirs(output_dir))
    results.extend(_validate_expected_files(contract, output_dir))
    results.extend(_validate_no_unexpected_managed_files(contract, output_dir))
    results.extend(_validate_python_syntax(artifacts))
    results.extend(_validate_contract_names(contract, artifacts))
    results.extend(_validate_pipeline_artifact_counts(contract, artifacts))
    results.extend(_validate_no_generated_placeholders(artifacts))
    results.extend(_validate_semantic_alignment(contract, output_dir, artifacts))
    return results


def validate_manifest_refs(manifest_path: Path, artifacts: list[ArtifactRef]) -> list[ValidationResult]:
    results = [
        ValidationResult(
            check_name="manifest_exists",
            status="PASS" if manifest_path.exists() else "FAIL",
            message="Manifest file exists" if manifest_path.exists() else "Manifest file is missing",
            path=manifest_path.as_posix(),
        )
    ]

    for artifact in artifacts:
        artifact_path = Path(artifact.path)
        results.append(
            ValidationResult(
                check_name="manifest_artifact_ref_exists",
                status="PASS" if artifact_path.exists() else "FAIL",
                message=f"Artifact reference exists: {artifact.artifact_type}"
                if artifact_path.exists()
                else f"Artifact reference missing: {artifact.artifact_type}",
                path=artifact.path,
            )
        )
    return results


def quality_gate(results: list[ValidationResult]) -> str:
    return "PASS" if not gate_blocking_failures(results) else "FAIL"


def gate_blocking_failures(results: list[ValidationResult]) -> list[ValidationResult]:
    return [
        result
        for result in results
        if result.status == "FAIL" and not _is_mvp_advisory_failure(result)
    ]


def _is_mvp_advisory_failure(result: ValidationResult) -> bool:
    if _strict_test_coverage_gate():
        return False
    return result.check_name in MVP_ADVISORY_CHECKS or result.check_name.startswith("ir_tests_")


def _strict_test_coverage_gate() -> bool:
    return os.getenv("AGENT5_STRICT_TEST_COVERAGE_GATE", "false").lower() in {"1", "true", "yes"}


def _validate_dirs(output_dir: Path) -> list[ValidationResult]:
    results: list[ValidationResult] = []
    for relative_dir in EXPECTED_OUTPUT_DIRS:
        path = output_dir / relative_dir
        results.append(
            ValidationResult(
                check_name="output_dir_exists",
                status="PASS" if path.is_dir() else "FAIL",
                message=f"Output directory present: {relative_dir}"
                if path.is_dir()
                else f"Output directory missing: {relative_dir}",
                path=path.as_posix(),
            )
        )
    return results


def _validate_expected_files(contract: BuildContract, output_dir: Path) -> list[ValidationResult]:
    expected_files = [output_dir / folder / filename for folder, filename in _expected_artifact_files(contract)]
    return [
        ValidationResult(
            check_name="expected_file_exists",
            status="PASS" if path.is_file() else "FAIL",
            message=f"Expected file present: {path.name}"
            if path.is_file()
            else f"Expected file missing: {path.name}",
            path=path.as_posix(),
        )
        for path in expected_files
    ]


def _validate_no_unexpected_managed_files(contract: BuildContract, output_dir: Path) -> list[ValidationResult]:
    expected_files = {(output_dir / folder / filename).resolve() for folder, filename in _expected_artifact_files(contract)}
    managed_patterns = [
        ("pyspark", "*.py"),
        ("dags", "*.py"),
        ("tests", "test_*.py"),
        ("terraform", "*.tf"),
    ]
    unexpected_files: list[Path] = []
    for folder, pattern in managed_patterns:
        directory = output_dir / folder
        if not directory.exists():
            continue
        for path in directory.glob(pattern):
            if path.is_file() and path.resolve() not in expected_files:
                unexpected_files.append(path)

    return [
        ValidationResult(
            check_name="unexpected_managed_file_absent",
            status="PASS" if not unexpected_files else "FAIL",
            message="No unexpected managed artifact files present"
            if not unexpected_files
            else f"Unexpected managed artifact files present: {', '.join(path.name for path in sorted(unexpected_files))}",
        )
    ]


def _validate_python_syntax(artifacts: list[ArtifactRef]) -> list[ValidationResult]:
    results: list[ValidationResult] = []
    for artifact in artifacts:
        path = Path(artifact.path)
        if path.suffix != ".py":
            continue
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            results.append(
                ValidationResult(
                    check_name="python_syntax",
                    status="PASS",
                    message=f"Python syntax valid: {path.name}",
                    path=path.as_posix(),
                )
            )
        except SyntaxError as exc:
            results.append(
                ValidationResult(
                    check_name="python_syntax",
                    status="FAIL",
                    message=str(exc),
                    path=path.as_posix(),
                )
            )
    return results


def _validate_contract_names(contract: BuildContract, artifacts: list[ArtifactRef]) -> list[ValidationResult]:
    expected_names = {filename for _, filename in _expected_artifact_files(contract)}
    generated_names = {Path(artifact.path).name for artifact in artifacts}
    missing = sorted(expected_names - generated_names)
    return [
        ValidationResult(
            check_name="contract_artifact_names",
            status="PASS" if not missing else "FAIL",
            message="Generated artifact names match build contract"
            if not missing
            else f"Generated artifacts missing from contract: {', '.join(missing)}",
        )
    ]


def _validate_pipeline_artifact_counts(contract: BuildContract, artifacts: list[ArtifactRef]) -> list[ValidationResult]:
    pipelines = _contract_pipelines(contract)
    if not pipelines:
        return []
    expected_count = len(pipelines)
    checks = [
        ("pyspark_job", "PySpark jobs"),
        ("airflow_dag", "Airflow DAGs"),
        ("pytest_scaffold", "pytest files"),
    ]
    results: list[ValidationResult] = []
    for artifact_type, label in checks:
        actual_count = len([artifact for artifact in artifacts if artifact.artifact_type == artifact_type])
        results.append(
            ValidationResult(
                check_name="pipeline_artifact_count",
                status="PASS" if actual_count == expected_count else "FAIL",
                message=f"Generated {actual_count} {label} for {expected_count} contract pipelines"
                if actual_count == expected_count
                else f"Expected {expected_count} {label}, generated {actual_count}",
            )
        )
    return results


def _validate_no_generated_placeholders(artifacts: list[ArtifactRef]) -> list[ValidationResult]:
    results: list[ValidationResult] = []
    for artifact in artifacts:
        if artifact.artifact_type not in SCANNED_ARTIFACT_TYPES:
            continue
        path = Path(artifact.path)
        text = _read_text(path)
        matches = _placeholder_matches(text)
        results.append(
            ValidationResult(
                check_name="generated_artifacts_no_placeholders",
                status="PASS" if not matches else "FAIL",
                message="Generated artifact contains no forbidden placeholders"
                if not matches
                else f"Generated artifact contains forbidden placeholders: {', '.join(matches)}",
                path=path.as_posix(),
            )
        )
    return results


def _validate_semantic_alignment(
    contract: BuildContract,
    output_dir: Path,
    artifacts: list[ArtifactRef],
) -> list[ValidationResult]:
    terraform_path = output_dir / "terraform" / "main.tf"
    terraform_variables_path = output_dir / "terraform" / "variables.tf"

    pyspark_paths = _artifact_paths(artifacts, "pyspark_job") or [output_dir / "pyspark" / contract.pyspark_job_file]
    dag_paths = _artifact_paths(artifacts, "airflow_dag") or [output_dir / "dags" / contract.dag_file]
    tests_paths = _artifact_paths(artifacts, "pytest_scaffold") or [output_dir / "tests" / contract.test_file]
    expected_job_files = [filename for folder, filename in _expected_artifact_files(contract) if folder == "pyspark"]
    all_pyspark_code = "\n".join(_read_text(path) for path in pyspark_paths)
    terraform_code = _read_text(terraform_path) + "\n" + _read_text(terraform_variables_path)

    results: list[ValidationResult] = []
    for pyspark_path in pyspark_paths:
        pipeline = _pipeline_for_artifact_path(contract, pyspark_path)
        results.extend(_validate_pyspark_semantics(contract, pyspark_path, _read_text(pyspark_path), pipeline))
    for dag_path in dag_paths:
        pipeline = _pipeline_for_artifact_path(contract, dag_path)
        results.extend(
            _validate_dag_semantics(
                contract,
                dag_path,
                _read_text(dag_path),
                all_pyspark_code,
                expected_job_files,
                pipeline,
            )
        )
    results.extend(_validate_terraform_semantics(contract, terraform_path, terraform_code))
    for tests_path in tests_paths:
        pipeline = _pipeline_for_artifact_path(contract, tests_path)
        results.extend(_validate_test_semantics(contract, tests_path, _read_text(tests_path), expected_job_files, pipeline))
    return results


def _validate_pyspark_semantics(
    contract: BuildContract,
    path: Path,
    code: str,
    pipeline: dict[str, object] | None = None,
) -> list[ValidationResult]:
    checks = [
        (
            "pyspark_required_functions",
            all(name in code for name in ["def build_spark", "def apply_transformations", "def apply_quality_rules", "def main"]),
            "PySpark job defines required Agent 5 functions",
            "PySpark job must define build_spark, apply_transformations, apply_quality_rules, and main",
        ),
        (
            "pyspark_no_literal_coalesce_zero",
            not re.search(r"coalesce\([^)]*,\s*0\s*\)", code),
            "PySpark coalesce uses Column literals correctly",
            "PySpark coalesce must use F.lit(0) or lit(0), not a raw Python integer",
        ),
        (
            "pyspark_no_column_fillna",
            "fillna(lit(" not in code and "fillna(F.lit(" not in code,
            "PySpark null-fill expressions use scalar/dict values or coalesce",
            "PySpark fillna must not receive lit()/F.lit(); use coalesce(..., lit(...)) or fillna with scalar/dict values",
        ),
        (
            "pyspark_function_imports_match_usage",
            _pyspark_function_imports_match_usage(code),
            "PySpark helper function imports match usage",
            "PySpark code must import helper functions it calls directly, such as when(...) or lit(...), or use functions as F",
        ),
        (
            "pyspark_preserves_derived_columns",
            _pyspark_preserves_derived_columns(code, pipeline),
            "PySpark job preserves derived columns after transformations",
            "PySpark job must preserve generated derived columns after transformations",
        ),
        (
            "pyspark_output_targets",
            (
                ("processed_output" in code or "processed-output" in code or "output_path" in code)
                and ("bigquery" in code.lower() or "format(\"bigquery\")" in code or "format('bigquery')" in code)
            ),
            "PySpark job includes processed output and BigQuery curated output",
            "PySpark job must write processed GCS/parquet output and curated BigQuery output",
        ),
        (
            "pyspark_runtime_hardening",
            _has_runtime_hardening(code) and ("sys.argv" not in code or "import sys" in code),
            "PySpark job includes schema, logging, argument validation, and BigQuery temp bucket configuration",
            "PySpark job must include explicit schemas, logging/error handling, runtime config validation, and BigQuery temporary bucket configuration",
        ),
    ]
    checks.extend(_pipeline_specific_pyspark_checks(code, pipeline))
    checks.extend(_ir_pyspark_checks(code, pipeline))
    return [_result(name, ok, passed, failed, path) for name, ok, passed, failed in checks]


def _validate_dag_semantics(
    contract: BuildContract,
    path: Path,
    dag_code: str,
    pyspark_code: str,
    expected_job_files: list[str] | None = None,
    pipeline: dict[str, object] | None = None,
) -> list[ValidationResult]:
    infrastructure = contract.infrastructure
    project_id = infrastructure.get("project_id") if isinstance(infrastructure, dict) else None
    dataset = _pipeline_dataset(contract, pipeline)
    raw_bucket = _nested_get(infrastructure, ["gcs_buckets", "raw"])
    processed_bucket = _nested_get(infrastructure, ["gcs_buckets", "processed"])
    expected_schedule = str((pipeline or {}).get("schedule") or contract.schedule)
    expected_retries = int((pipeline or {}).get("retries") or contract.retries)
    checks = [
        (
            "dag_no_placeholder_paths",
            not _placeholder_matches(dag_code)
            and any(job_file in dag_code for job_file in (expected_job_files or [contract.pyspark_job_file])),
            "DAG references the generated PySpark job without placeholder paths",
            "DAG must not use placeholder values and must reference the generated PySpark job file",
        ),
        (
            "dag_uses_configured_data_targets",
            (not raw_bucket or str(raw_bucket) in dag_code)
            and (not processed_bucket or str(processed_bucket) in dag_code)
            and (not project_id or str(project_id) in dag_code)
            and (not dataset or str(dataset) in dag_code),
            "DAG uses configured project, dataset, and GCS data targets when supplied",
            "DAG must use configured project_id, BigQuery dataset, raw bucket, and processed bucket values when they are supplied",
        ),
        (
            "dag_schedule_and_retries",
            _dag_schedule_matches(expected_schedule, dag_code) and str(expected_retries) in dag_code,
            "DAG uses build contract schedule and retry count",
            f"DAG must use canonical schedule {expected_schedule!r} and retry count {expected_retries}",
        ),
        (
            "dag_application_reference_deployable",
            _dag_application_reference_deployable(dag_code),
            "DAG references a cluster-readable PySpark application location",
            "DAG must submit Dataproc jobs from a cluster-readable gs:// PySpark job URI or a variable-backed URI, not a local Airflow path or bare filename",
        ),
        (
            "dag_gcs_bucket_names_valid",
            all(_valid_gcs_bucket_name(name) for name in _extract_gcs_bucket_names(dag_code)),
            "DAG GCS bucket names are valid",
            "DAG GCS bucket names must be lowercase DNS-compatible names without underscores",
        ),
        (
            "dag_job_interface_matches_pyspark",
            _dag_interface_matches_job(dag_code, pyspark_code),
            "DAG parameters match the generated PySpark job interface",
            "DAG must pass Spark conf values or CLI args that the PySpark job actually consumes",
        ),
    ]
    return [_result(name, ok, passed, failed, path) for name, ok, passed, failed in checks]


def _validate_terraform_semantics(contract: BuildContract, path: Path, code: str) -> list[ValidationResult]:
    infrastructure = contract.infrastructure
    raw_bucket = _nested_get(infrastructure, ["gcs_buckets", "raw"])
    processed_bucket = _nested_get(infrastructure, ["gcs_buckets", "processed"])
    dataset = infrastructure.get("bigquery_dataset") if isinstance(infrastructure, dict) else None
    datasets = _contract_datasets(contract)
    checks = [
        (
            "terraform_no_placeholders",
            not _placeholder_matches(code),
            "Terraform contains no forbidden placeholder values",
            "Terraform must not contain your-*, raw-bucket, processed-bucket, /path/to, TODO, FIXME, or placeholder values",
        ),
        (
            "terraform_native_hcl",
            _terraform_is_native_hcl(code),
            "Terraform files use native HCL syntax",
            "Terraform .tf files must be native HCL, not JSON Terraform syntax; use .tf.json only for JSON syntax",
        ),
        (
            "terraform_has_bigquery_dataset",
            "google_bigquery_dataset" in code
            and (
                (not dataset or str(dataset) in code or "var.bigquery_dataset" in code)
                if not datasets
                else ("var.bigquery_dataset" in code or all(dataset_name in code for dataset_name in datasets))
            ),
            "Terraform creates the requested BigQuery dataset",
            "Terraform must include google_bigquery_dataset for the requested curated dataset",
        ),
        (
            "terraform_required_variables",
            all(
                f'variable "{name}"' in code
                for name in ["project_id", "region", "raw_bucket_name", "processed_bucket_name", "bigquery_dataset"]
            ),
            "Terraform exposes required deployment variables",
            "Terraform must define project_id, region, raw_bucket_name, processed_bucket_name, and bigquery_dataset variables",
        ),
        (
            "terraform_uses_exact_bucket_names",
            _terraform_references_bucket(code, raw_bucket, "raw_bucket_name")
            and _terraform_references_bucket(code, processed_bucket, "processed_bucket_name"),
            "Terraform preserves exact configured GCS bucket names",
            "Terraform must use exact raw and processed bucket names from the input contract",
        ),
        (
            "terraform_gcs_bucket_names_valid",
            all(
                _valid_gcs_bucket_name(str(bucket))
                for bucket in [raw_bucket, processed_bucket]
                if bucket is not None
            ),
            "Terraform GCS bucket names are valid",
            "Terraform GCS bucket names must be lowercase DNS-compatible names without underscores",
        ),
        (
            "terraform_dataproc_cluster",
            "google_dataproc_cluster" in code
            and ("worker_config" in code or "worker_machine_type" in code or "n2-standard-8" in code)
            and "your-dataproc-cluster" not in code,
            "Terraform provisions Dataproc with worker sizing variables",
            "Terraform must include Dataproc cluster resources with worker sizing",
        ),
        (
            "terraform_dataproc_cluster_valid_shape",
            _terraform_dataproc_cluster_has_valid_shape(code),
            "Terraform Dataproc cluster uses provider-compatible cluster_config/gce_cluster_config nesting",
            "Terraform Dataproc cluster must nest master_config, worker_config, service_account, and subnetwork inside cluster_config/gce_cluster_config",
        ),
        (
            "terraform_storage_resources",
            code.count("google_storage_bucket") >= 2,
            "Terraform provisions raw and processed storage buckets",
            "Terraform must include separate raw and processed google_storage_bucket resources",
        ),
        (
            "terraform_provider_and_version_pinned",
            "terraform {" in code and "required_version" in code and "required_providers" in code and "hashicorp/google" in code,
            "Terraform pins required version and Google provider",
            "Terraform must include terraform required_version and required_providers for hashicorp/google",
        ),
        (
            "terraform_service_account_and_iam",
            "google_service_account" in code
            and ("google_project_iam_member" in code or "google_project_iam_binding" in code)
            and "roles/dataproc.worker" in code,
            "Terraform provisions service account and IAM bindings",
            "Terraform must include a Dataproc service account and IAM bindings for worker execution and data access",
        ),
        (
            "terraform_labels_networking_lifecycle",
            "labels" in code and "subnetwork" in code and "lifecycle_rule" in code,
            "Terraform includes labels, networking, and storage lifecycle policy",
            "Terraform must include resource labels, network/subnetwork configuration, and storage lifecycle policy",
        ),
    ]
    return [_result(name, ok, passed, failed, path) for name, ok, passed, failed in checks]


def _validate_test_semantics(
    contract: BuildContract,
    path: Path,
    code: str,
    expected_job_files: list[str] | None = None,
    pipeline: dict[str, object] | None = None,
) -> list[ValidationResult]:
    expected_module_names = [Path(file).stem for file in (expected_job_files or [contract.pyspark_job_file])]
    business_rule_failure = _test_business_rule_failure_message(code, pipeline)
    edge_case_failure = _test_edge_case_failure_message(code, pipeline)
    checks = [
        (
            "tests_import_generated_job",
            any(module_name in code for module_name in expected_module_names)
            and ("sys.path" in code or "importlib" in code)
            and '"scripts"' not in code
            and "'scripts'" not in code,
            "Tests import the generated PySpark job robustly",
            "Tests must import from the generated pyspark directory, not ../scripts, using sys.path or importlib",
        ),
        (
            "tests_col_import_matches_usage",
            "col(" not in code or " import col" in code or "import functions as F" in code or "F.col(" in code,
            "Tests import Spark col helper when they use it",
            "Tests that call col(...) must import col, or use pyspark.sql.functions as F",
        ),
        (
            "tests_do_not_execute_at_import",
            not _executes_test_functions_at_import(code),
            "Tests do not execute test functions at module import time",
            "Generated test module must not call test_* functions at import time",
        ),
        (
            "tests_import_path_file_relative",
            "pyspark" not in code or "__file__" in code,
            "Tests resolve generated PySpark import path relative to the test file",
            "Generated tests must resolve ../pyspark with Path(__file__).resolve(), not the current working directory",
        ),
        (
            "tests_define_spark_session_fixture",
            _tests_define_spark_session_fixture(code),
            "Tests define a valid pytest SparkSession fixture when fixtures depend on it",
            "Generated tests must decorate spark_session/spark with @pytest.fixture before other fixtures request it",
        ),
        (
            "tests_cover_business_rules",
            _tests_cover_pipeline_business_rules(code, pipeline),
            f"Tests cover {_pipeline_kind(pipeline, code)} pipeline business rules",
            business_rule_failure,
        ),
        (
            "tests_execute_quality_rules",
            _tests_execute_quality_rules(code),
            "Tests execute apply_quality_rules instead of only importing it",
            "Generated tests must call apply_quality_rules on transformed data before asserting quality-rule outcomes",
        ),
        (
            "tests_cover_production_edge_cases",
            _tests_cover_production_edge_cases(code, pipeline),
            f"Tests cover {_pipeline_kind(pipeline, code)} pipeline edge cases and exact outputs",
            edge_case_failure,
        ),
        (
            "tests_use_spark_compatible_typed_fixtures",
            _tests_use_spark_compatible_typed_fixtures(code),
            "Tests use Spark-compatible typed fixtures for TimestampType, DateType, and DecimalType",
            "Tests using TimestampType/DateType/DecimalType schemas must use datetime/date/Decimal objects instead of string timestamps/dates or floats",
        ),
    ]
    checks.extend(_ir_test_checks(code, pipeline))
    return [_result(name, ok, passed, failed, path) for name, ok, passed, failed in checks]


def _dag_interface_matches_job(dag_code: str, pyspark_code: str) -> bool:
    uses_cli = "argparse" in pyspark_code or "sys.argv" in pyspark_code
    dag_passes_cli = (
        "application_args" in dag_code
        or "args=[" in dag_code.replace(" ", "")
        or "--processed-output" in dag_code
        or "--input" in dag_code
        or "--output" in dag_code
    )
    uses_spark_conf = "spark.conf.get" in pyspark_code
    dag_passes_conf = "conf=" in dag_code or "spark.agent5." in dag_code
    return (uses_cli and dag_passes_cli) or (uses_spark_conf and dag_passes_conf)


def _artifact_paths(artifacts: list[ArtifactRef], artifact_type: str) -> list[Path]:
    return [Path(artifact.path) for artifact in artifacts if artifact.artifact_type == artifact_type]


def _expected_artifact_files(contract: BuildContract) -> list[tuple[str, str]]:
    pipelines = _contract_pipelines(contract)
    if not pipelines:
        return [
            ("pyspark", contract.pyspark_job_file),
            ("dags", contract.dag_file),
            ("terraform", "main.tf"),
            ("terraform", "variables.tf"),
            ("tests", contract.test_file),
        ]

    expected: list[tuple[str, str]] = []
    for pipeline in pipelines:
        pipeline_id = str(pipeline.get("pipeline_id") or "").strip()
        if not pipeline_id:
            continue
        expected.extend(
            [
                ("pyspark", f"{pipeline_id}_job.py"),
                ("dags", f"{pipeline_id}_dag.py"),
                ("tests", f"test_{pipeline_id}_transformations.py"),
            ]
        )
    expected.extend([("terraform", "main.tf"), ("terraform", "variables.tf")])
    return expected


def _contract_pipelines(contract: BuildContract) -> list[dict[str, object]]:
    return [pipeline for pipeline in contract.pipelines if isinstance(pipeline, dict)]


def _pipeline_for_artifact_path(contract: BuildContract, path: Path) -> dict[str, object] | None:
    stem = path.stem.lower()
    for pipeline in _contract_pipelines(contract):
        pipeline_id = str(pipeline.get("pipeline_id") or "").lower()
        if pipeline_id and pipeline_id in stem:
            return pipeline
    return None


def _pipeline_kind(pipeline: dict[str, object] | None, path_or_code: str = "") -> str:
    return "generic"


def _pipeline_specific_pyspark_checks(code: str, pipeline: dict[str, object] | None) -> list[tuple[str, bool, str, str]]:
    compact = code.replace(" ", "").replace("\n", "")
    arbitrary_subset_dedupe = ".dropDuplicates(subset=[" in compact
    return [
        (
            "pyspark_generic_pipeline_rules",
            "def apply_transformations" in code
            and "def apply_quality_rules" in code
            and ("MIGRATION_IR" in code or any(token in code for token in ["filter", "groupBy", "join", "withColumn", "select"])),
            "PySpark job implements explicit transformation and quality-rule functions",
            "Pipeline jobs must implement transformation logic and explicit quality rules from the build contract or migration IR",
        ),
        (
            "pyspark_latest_record_deduplication",
            not arbitrary_subset_dedupe or _uses_latest_record_deduplication(code),
            "PySpark deduplicates business records deterministically when using key-based dedupe",
            "PySpark must not use arbitrary dropDuplicates(subset=[...]) for business records; use Window.partitionBy with descending latest timestamp and row_number instead",
        ),
        (
            "pyspark_inventory_quality_rules",
            "inventory" not in str((pipeline or {}).get("pipeline_id") or "").lower()
            or ("sku_id" in code and "warehouse_id" in code and ".isNotNull()" in code),
            "Inventory PySpark quality rules enforce required SKU and warehouse keys",
            "Inventory pipelines must filter null sku_id and warehouse_id before publishing",
        ),
    ]


def _ir_pyspark_checks(code: str, pipeline: dict[str, object] | None) -> list[tuple[str, bool, str, str]]:
    operations = _pipeline_ir_operations(pipeline)
    if not operations:
        return []
    checks: list[tuple[str, bool, str, str]] = [
        (
            "ir_logic_fidelity_complete",
            str((pipeline or {}).get("logic_fidelity") or "").lower() == "complete",
            "Migration IR has complete semantic operation coverage",
            "Migration IR is partial or missing semantic operations; do not pass scaffold output as migrated code",
        ),
        (
            "ir_embedded_in_pyspark",
            "MIGRATION_IR" in code and "apply_operations" in code,
            "PySpark job embeds and executes the migration IR",
            "PySpark job must embed MIGRATION_IR and execute it through apply_operations",
        ),
        (
            "ir_read_sources_are_not_targets",
            _ir_sources_exclude_targets(pipeline),
            "Migration IR read sources exclude target outputs",
            "Migration IR must not include target outputs such as Q1/Q2 as read sources",
        ),
        (
            "ir_read_operations_drive_ingest",
            "_read_source" in code and "_read_operation" in code and ".csv(path)" in code and "source_frames" in code,
            "PySpark reads are driven by IR read operations",
            "PySpark must execute IR read operations by named source and honor source parser options",
        ),
        (
            "ir_uses_named_source_frames",
            "source_frames: dict[str, DataFrame]" in code and "def apply_operations(source_frames" in code and "secondary_df" not in code,
            "PySpark executes IR against named source frames",
            "PySpark must not collapse IR sources into primary_df/secondary_df positional execution",
        ),
        (
            "ir_operation_outputs_align_targets",
            _ir_operation_outputs_align_targets(pipeline),
            "Migration IR operations only produce columns declared by the target output contract",
            "Migration IR includes operation outputs that do not belong to this pipeline target; remove cross-workflow contamination",
        ),
        (
            "ir_schema_not_generic_when_evidence_exists",
            _ir_schema_not_generic_when_evidence_exists(pipeline, code),
            "Migration IR uses source-evidenced schemas instead of generic scaffolding",
            "Source evidence exists, but generated PySpark still uses only generic record_id/value-style schemas",
        ),
        (
            "ir_schema_not_error_metadata_only",
            _ir_schema_not_error_metadata_only(pipeline),
            "Migration IR keeps error metadata separate from business schemas",
            "Migration IR maps business sources/targets only to error or exception metadata fields",
        ),
        (
            "ir_operations_are_executable_not_annotations",
            _ir_operations_are_executable_not_annotations(code, operations),
            "PySpark implements evidenced operations as executable transformations",
            "PySpark records evidenced operations as metadata/annotations without executable equivalent behavior",
        ),
    ]
    operation_types = {str(operation.get("type") or "") for operation in operations}
    if "aggregate" in operation_types:
        checks.append(
            (
                "ir_aggregate_operations_covered",
                all(token in code for token in ["F.sum", "F.min", "F.max"]) or "F.sum" in code,
                "PySpark covers IR aggregate operations",
                "PySpark must implement IR aggregate operations with Spark aggregate functions",
            )
        )
    if "router" in operation_types:
        checks.append(
            (
                "ir_router_operations_covered",
                "_router_outputs" in code and "otherwise" in code and "between" in code,
                "PySpark covers IR router operations",
                "PySpark must implement router outputs for branch conditions",
            )
        )
    if "filter" in operation_types:
        checks.append(
            (
                "ir_filter_operations_covered",
                "_apply_filter" in code and ".filter" in code,
                "PySpark covers IR filter operations",
                "PySpark must implement IR filter operations",
            )
        )
    if "rank" in operation_types:
        checks.append(
            (
                "ir_rank_operations_covered",
                "Window.orderBy" in code and "F.row_number" in code,
                "PySpark covers IR rank operations",
                "PySpark must implement IR rank operations using a deterministic Spark Window",
            )
        )
    if "join" in operation_types:
        checks.append(
            (
                "ir_join_operations_covered",
                "_apply_join" in code and ".join" in code and "secondary_df.select" not in code,
                "PySpark covers IR join operations",
                "PySpark must join full secondary DataFrames, not only projected join keys",
            )
        )
        checks.append(
            (
                "ir_join_handles_column_collisions",
                "_safe_join_right_frame" in code and "withColumnRenamed" in code,
                "PySpark handles duplicate column names during IR joins",
                "PySpark must rename or drop duplicate right-side columns before joining",
            )
        )
    migration_ir = (pipeline or {}).get("migration_ir")
    if isinstance(migration_ir, dict) and migration_ir.get("reconciliation_metrics"):
        reconciliation_metrics = {str(metric) for metric in migration_ir.get("reconciliation_metrics", []) if metric}
        checks.append(
            (
                "ir_reconciliation_metrics_emitted",
                "def _emit_reconciliation" in code
                and "--reconciliation-output" in code
                and "output_rows" in code
                and _reconciliation_code_covers_metrics(code, reconciliation_metrics),
                "PySpark emits reconciliation metrics declared by migration IR",
                "PySpark must write reconciliation metrics for migration validation",
            )
        )
    if _ir_targets_require_casts(pipeline):
        checks.append(
            (
                "ir_target_datatypes_cast",
                ("DecimalType" in code and ".cast(DecimalType" in code)
                or ("IntegerType" in code and ".cast(IntegerType" in code),
                "PySpark casts target columns according to IR target datatypes",
                "PySpark must cast precision-bearing target columns before writing",
            )
        )
    return checks


def _ir_test_checks(code: str, pipeline: dict[str, object] | None) -> list[tuple[str, bool, str, str]]:
    operations = _pipeline_ir_operations(pipeline)
    if not operations:
        return []
    operation_types = {str(operation.get("type") or "") for operation in operations}
    checks: list[tuple[str, bool, str, str]] = [
        (
            "ir_tests_execute_operations",
            "apply_operations" in code and "outputs" in code and not _tests_are_structural_only(code),
            "Tests execute migration IR operations",
            "Tests must call apply_operations and assert concrete behavior without smoke counts or self-derived expected rows",
        ),
        (
            "ir_tests_not_structural_only",
            not _tests_are_structural_only(code) and _tests_assert_exact_outputs(code),
            "Tests assert behavioral outputs rather than only structure",
            "Tests must contain literal expected rows/values and must not rely on count() >= 0, column-only, or self-comparison assertions",
        )
    ]
    if "aggregate" in operation_types:
        checks.append(
            (
                "ir_tests_cover_aggregate_outputs",
                any(_target_column_mentioned_in_code(code, column) for column in _ir_target_columns(pipeline)),
                "Tests assert IR aggregate outputs",
                "Tests must assert exact aggregate output values from the migration IR",
            )
        )
    if "router" in operation_types:
        checks.append(
            (
                "ir_tests_cover_router_outputs",
                "issubset(set(outputs))" in code and "output.count()" in code,
                "Tests assert IR router outputs",
                "Tests must assert router branch outputs and counts",
            )
        )
    if "filter" in operation_types:
        checks.append(
            (
                "ir_tests_cover_filter_outputs",
                "> 0" in code,
                "Tests assert IR filter outputs",
                "Tests must assert filtered boundary behavior",
            )
        )
    if "rank" in operation_types:
        checks.append(
            (
                "ir_tests_cover_rank_outputs",
                "range(1, len(result_dicts) + 1)" in code,
                "Tests assert IR rank outputs",
                "Tests must assert deterministic rank output values",
            )
        )
    return checks


def _pipeline_ir_operations(pipeline: dict[str, object] | None) -> list[dict[str, object]]:
    migration_ir = (pipeline or {}).get("migration_ir")
    if not isinstance(migration_ir, dict):
        return []
    operations = migration_ir.get("operations")
    if not isinstance(operations, list):
        return []
    return [operation for operation in operations if isinstance(operation, dict) and operation.get("type") not in {"read", "write"}]


def _ir_schema_not_generic_when_evidence_exists(pipeline: dict[str, object] | None, code: str) -> bool:
    if not _pipeline_has_source_evidence(pipeline):
        return True
    source_columns = _ir_source_column_names(pipeline)
    target_columns = _ir_target_columns(pipeline)
    evidenced_columns = {column.lower() for column in source_columns + target_columns if column}
    if evidenced_columns - GENERIC_SCHEMA_COLUMNS:
        return bool(evidenced_columns - GENERIC_SCHEMA_COLUMNS) and not _code_uses_only_generic_schema(code)
    return False


def _pipeline_has_source_evidence(pipeline: dict[str, object] | None) -> bool:
    if not isinstance(pipeline, dict):
        return False
    for key in ["source_evidence", "implementation_ir", "migration_ir"]:
        value = pipeline.get(key)
        if isinstance(value, dict) and any(value.values()):
            return True
    return False


def _ir_source_column_names(pipeline: dict[str, object] | None) -> list[str]:
    migration_ir = (pipeline or {}).get("migration_ir")
    if not isinstance(migration_ir, dict):
        return []
    columns: list[str] = []
    for source in migration_ir.get("sources", []):
        if not isinstance(source, dict):
            continue
        for column in source.get("columns", []):
            if isinstance(column, dict) and column.get("name"):
                columns.append(str(column["name"]))
            elif isinstance(column, str):
                columns.append(column)
    return columns


def _code_uses_only_generic_schema(code: str) -> bool:
    generic_mentions = all(re.search(rf"[\"']{column}[\"']", code) for column in GENERIC_SCHEMA_COLUMNS)
    real_schema_markers = [
        match.group("name").lower()
        for match in re.finditer(r"StructField\([\"'](?P<name>[A-Za-z][A-Za-z0-9_-]+)[\"']", code)
    ]
    ir_literal_columns = [
        match.group("name").lower()
        for match in re.finditer(r"[\"']name[\"']\s*:\s*[\"'](?P<name>[A-Za-z][A-Za-z0-9_-]+)[\"']", code)
    ]
    non_generic_schema_columns = {
        name
        for name in [*real_schema_markers, *ir_literal_columns]
        if name not in GENERIC_SCHEMA_COLUMNS
    }
    return generic_mentions and not non_generic_schema_columns


def _ir_schema_not_error_metadata_only(pipeline: dict[str, object] | None) -> bool:
    if not _pipeline_has_source_evidence(pipeline):
        return True
    has_runtime_sources = bool(_pipeline_ir_operations(pipeline)) or bool(
        ((pipeline or {}).get("source_evidence") or {}).get("file_access")  # type: ignore[union-attr]
        if isinstance((pipeline or {}).get("source_evidence"), dict)
        else False
    )
    if not has_runtime_sources:
        return True
    columns = _ir_source_column_names(pipeline) + _ir_target_columns(pipeline)
    meaningful_columns = [column for column in columns if column]
    if not meaningful_columns:
        return False
    return not all(_looks_like_error_metadata_column(column) for column in meaningful_columns)


def _looks_like_error_metadata_column(column: str) -> bool:
    normalized = column.lower()
    return any(token in normalized for token in ["abend", "error", "exception", "fault", "failure"])


def _ir_operations_are_executable_not_annotations(code: str, operations: list[dict[str, object]]) -> bool:
    operation_types = {str(operation.get("type") or "").lower() for operation in operations}
    annotation_only_types = {"call_program", "schema_from_copybook", "file_access_marker"}
    executable_types = operation_types - annotation_only_types
    if not executable_types:
        return False
    if executable_types <= {"file_access_read", "file_access_write"}:
        return "_apply_file_access_read" in code and "_apply_file_access_write" in code
    executable_markers = {
        "filter": ["_apply_filter", ".filter("],
        "join": ["_apply_join", ".join("],
        "aggregate": ["groupBy", ".agg("],
        "rank": ["Window.orderBy", "row_number"],
        "router": ["_router_outputs", "when("],
        "derive": ["withColumn", "F.expr"],
        "dedupe": ["dropDuplicates", "row_number"],
        "file_access_read": ["_apply_file_access_read"],
        "file_access_write": ["_apply_file_access_write"],
    }
    implemented = 0
    for operation_type in executable_types:
        markers = executable_markers.get(operation_type, [])
        if markers and all(marker in code for marker in markers):
            implemented += 1
    return implemented >= max(1, len(executable_types) // 2)


def _ir_target_columns(pipeline: dict[str, object] | None) -> list[str]:
    migration_ir = (pipeline or {}).get("migration_ir")
    if not isinstance(migration_ir, dict):
        return []
    columns: list[str] = []
    for target in migration_ir.get("targets", []):
        if not isinstance(target, dict):
            continue
        for column in target.get("columns", []):
            if isinstance(column, dict) and column.get("name"):
                columns.append(str(column["name"]))
    return list(dict.fromkeys(columns))


def _ir_derived_columns(pipeline: dict[str, object] | None) -> list[str]:
    columns: list[str] = []
    for operation in _pipeline_ir_operations(pipeline):
        if str(operation.get("type") or "") in {"derive", "map_column", "expression", "rank"}:
            column = operation.get("column") or operation.get("alias") or operation.get("name")
            if column:
                columns.append(str(column))
    return list(dict.fromkeys(columns))


def _target_column_mentioned_in_code(code: str, column: str) -> bool:
    return str(column) in code


def _tests_cover_ir_operation_shape(code: str, pipeline: dict[str, object] | None) -> bool:
    operation_types = {str(operation.get("type") or "") for operation in _pipeline_ir_operations(pipeline)}
    if not operation_types:
        return True
    evidence_by_operation = {
        "aggregate": ["groupBy", "agg", "row_count", "expected_rows"],
        "filter": ["filter", "apply_quality_rules", "expected_rows"],
        "join": ["join", "source_frames", "expected_rows"],
        "rank": ["row_number", "rank", "expected_rows"],
        "router": ["outputs", "target", "expected_rows"],
        "derive": ["withColumn", "expected_rows"],
    }
    for operation_type in operation_types:
        evidence = evidence_by_operation.get(operation_type)
        if evidence and not any(token in code for token in evidence):
            return False
    return True


def _ir_sources_exclude_targets(pipeline: dict[str, object] | None) -> bool:
    migration_ir = (pipeline or {}).get("migration_ir")
    if not isinstance(migration_ir, dict):
        return True
    targets = {
        str(target.get("name") or "").lower()
        for target in migration_ir.get("targets", [])
        if isinstance(target, dict)
    }
    read_sources = {
        str(operation.get("source") or "").lower()
        for operation in migration_ir.get("operations", [])
        if isinstance(operation, dict) and operation.get("type") == "read"
    }
    return not (targets & read_sources)


def _ir_operation_outputs_align_targets(pipeline: dict[str, object] | None) -> bool:
    migration_ir = (pipeline or {}).get("migration_ir")
    if not isinstance(migration_ir, dict):
        return True
    target_columns = _ir_target_column_names(migration_ir)
    if not target_columns:
        return True
    target_column_set = {_normalize_identifier(column) for column in target_columns}
    mapped_intermediate_aliases: set[str] = set()
    for operation in _pipeline_ir_operations(pipeline):
        if operation.get("type") != "aggregate":
            continue
        metrics = operation.get("metrics")
        if not isinstance(metrics, list):
            continue
        for metric in metrics:
            if not isinstance(metric, dict):
                continue
            alias = _normalize_identifier(str(metric.get("alias") or ""))
            source_alias = _normalize_identifier(str(metric.get("source_alias") or ""))
            if alias in target_column_set and source_alias:
                mapped_intermediate_aliases.add(source_alias)
    for operation in _pipeline_ir_operations(pipeline):
        if operation.get("type") != "aggregate":
            continue
        metrics = operation.get("metrics")
        if not isinstance(metrics, list):
            continue
        for metric in metrics:
            if not isinstance(metric, dict):
                continue
            alias = str(metric.get("alias") or "").strip()
            normalized_alias = _normalize_identifier(alias)
            if alias and normalized_alias not in target_column_set and normalized_alias not in mapped_intermediate_aliases:
                return False
    return True


def _ir_target_column_names(migration_ir: dict[str, object]) -> list[str]:
    names: list[str] = []
    for target in migration_ir.get("targets", []):
        if not isinstance(target, dict):
            continue
        columns = target.get("columns")
        if not isinstance(columns, list):
            continue
        for column in columns:
            if isinstance(column, dict) and column.get("name"):
                names.append(str(column["name"]))
    return names


def _normalize_identifier(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _ir_targets_require_casts(pipeline: dict[str, object] | None) -> bool:
    migration_ir = (pipeline or {}).get("migration_ir")
    if not isinstance(migration_ir, dict):
        return False
    for target in migration_ir.get("targets", []):
        if not isinstance(target, dict):
            continue
        columns = target.get("columns")
        if not isinstance(columns, list):
            continue
        for column in columns:
            if not isinstance(column, dict):
                continue
            type_name = str(column.get("type") or "").lower()
            if "(" in type_name and ")" in type_name:
                return True
    return False


def _reconciliation_code_covers_metrics(code: str, metrics: set[str]) -> bool:
    required_tokens = {
        "matched_rows": ["_join_reconciliation", "matched_rows"],
        "unmatched_left": ["_join_reconciliation", "unmatched_left"],
        "unmatched_right": ["_join_reconciliation", "unmatched_right"],
        "filter_counts": ["filter_counts", "_initial_working_frame"],
        "branch_counts": ["branch_counts", "json.dumps"],
        "ranked_rows": ["ranked_rows"],
        "rerun_stability": ["rerun_stability", "_dataframe_checksum"],
    }
    for metric in metrics:
        tokens = required_tokens.get(metric)
        if tokens and not all(token in code for token in tokens):
            return False
    return True


def _pipeline_dataset(contract: BuildContract, pipeline: dict[str, object] | None) -> object | None:
    target = (pipeline or {}).get("target")
    if isinstance(target, dict):
        table = target.get("bigquery_table")
        if isinstance(table, str) and ":" in table and "." in table:
            return table.split(":", 1)[1].split(".", 1)[0]
    infrastructure = contract.infrastructure
    return infrastructure.get("bigquery_dataset") if isinstance(infrastructure, dict) else None


def _contract_datasets(contract: BuildContract) -> set[str]:
    datasets: set[str] = set()
    infrastructure = contract.infrastructure
    raw_datasets = infrastructure.get("bigquery_datasets") if isinstance(infrastructure, dict) else None
    if isinstance(raw_datasets, list):
        for item in raw_datasets:
            if isinstance(item, dict) and item.get("dataset_id"):
                datasets.add(str(item["dataset_id"]))
    for pipeline in _contract_pipelines(contract):
        dataset = _pipeline_dataset(contract, pipeline)
        if dataset:
            datasets.add(str(dataset))
    return datasets


def _dag_application_reference_deployable(dag_code: str) -> bool:
    dataproc_uris = _extract_dataproc_main_python_file_uris(dag_code)
    if dataproc_uris:
        return all(value.startswith("gs://") or _variable_backed_uri(value) for value in dataproc_uris)
    if "main_python_file_uri" in dag_code and "DataprocSubmitJobOperator" in dag_code:
        return False
    for key in ["main", "application"]:
        for match in re.finditer(rf"\b{key}\s*=\s*([\"'])(?P<value>.+?)\1", dag_code):
            value = match.group("value").strip()
            if value.endswith(".py") and "/" not in value and not value.startswith("gs://"):
                return False
            if value.endswith(".py") and value.startswith("/"):
                return False
    return True


def _extract_dataproc_main_python_file_uris(dag_code: str) -> list[str]:
    values = [
        match.group("value").strip()
        for match in re.finditer(
            r"['\"]main_python_file_uri['\"]\s*:\s*([\"'])(?P<value>.+?)\1",
            dag_code,
        )
    ]
    values.extend(
        match.group("value").strip()
        for match in re.finditer(
            r"\bmain_python_file_uri\s*=\s*([\"'])(?P<value>.+?)\1",
            dag_code,
        )
    )
    for match in re.finditer(
        r"['\"]main_python_file_uri['\"]\s*:\s*(?P<name>[A-Za-z_][A-Za-z0-9_]*)",
        dag_code,
    ):
        variable_name = match.group("name")
        assignment = re.search(
            rf"\b{re.escape(variable_name)}\s*=\s*([\"'])(?P<value>.+?)\1",
            dag_code,
        )
        if assignment:
            values.append(assignment.group("value").strip())
        else:
            values.append(f"{{{variable_name}}}")
    return values


def _variable_backed_uri(value: str) -> bool:
    return any(token in value for token in ["{{", "}}", "{", "}", "Variable.get", "os.environ"])


def _uses_latest_record_deduplication(code: str) -> bool:
    compact = code.replace(" ", "").replace("\n", "")
    has_window = "Window.partitionBy" in code
    orders_by_latest = ".desc" in code or "desc_nulls_last" in code
    ranks_rows = "row_number()" in code or "F.row_number()" in code or "rank()" in code or "F.rank()" in code
    avoids_arbitrary_drop = ".dropDuplicates(subset=[" not in compact
    return has_window and orders_by_latest and ranks_rows and avoids_arbitrary_drop


def _has_runtime_hardening(code: str) -> bool:
    return (
        "StructType" in code
        and "logging" in code
        and (
            "LOGGER.exception" in code
            or "logger.exception" in code
            or "logging.error" in code
            or "logging.exception" in code
            or "except Exception" in code
        )
        and (
            "_require_args" in code
            or "Missing required runtime arguments" in code
            or "required=True" in code
            or ("_source_input_path" in code and "Missing input path for source" in code)
        )
        and "temporaryGcsBucket" in code
    )


def _pyspark_function_imports_match_usage(code: str) -> bool:
    imported_functions = _direct_pyspark_function_imports(code)
    uses_functions_alias = bool(re.search(r"import\s+pyspark\.sql\.functions\s+as\s+F", code)) or bool(
        re.search(r"from\s+pyspark\.sql\s+import\s+functions\s+as\s+F", code)
    )
    if uses_functions_alias:
        return True

    for function_name in ["col", "to_date", "coalesce", "lit", "when", "row_number"]:
        direct_call = bool(re.search(rf"(?<![\w.]){function_name}\s*\(", code))
        if direct_call and function_name not in imported_functions:
            return False
    return True


def _direct_pyspark_function_imports(code: str) -> set[str]:
    imported: set[str] = set()
    for match in re.finditer(r"from\s+pyspark\.sql\.functions\s+import\s+(?P<names>[^\n]+)", code):
        for raw_name in match.group("names").split(","):
            name = raw_name.strip().split(" as ", 1)[0].strip()
            if name:
                imported.add(name)
    return imported


def _pyspark_preserves_derived_columns(code: str, pipeline: dict[str, object] | None = None) -> bool:
    derived_columns = _ir_derived_columns(pipeline)
    if not derived_columns:
        return True
    selected_star = "['*']" in code or '["*"]' in code
    if not selected_star:
        return True
    return all(column in code for column in derived_columns)


def _appears_before(code: str, first: str, second: str) -> bool:
    first_index = code.find(first)
    second_index = code.find(second)
    return first_index != -1 and second_index != -1 and first_index < second_index


def _tests_cover_pipeline_business_rules(code: str, pipeline: dict[str, object] | None) -> bool:
    target_columns = _ir_target_columns(pipeline)
    return (
        "apply_transformations" in code
        and "apply_quality_rules" in code
        and not _tests_are_structural_only(code)
        and _tests_assert_exact_outputs(code)
        and (not target_columns or any(_target_column_mentioned_in_code(code, column) for column in target_columns))
    )


def _test_business_rule_failure_message(code: str, pipeline: dict[str, object] | None) -> str:
    missing: list[str] = []
    if "apply_transformations" not in code:
        missing.append("apply_transformations call")
    if "apply_quality_rules" not in code:
        missing.append("apply_quality_rules call")
    if not _tests_assert_exact_outputs(code):
        missing.append("exact expected output rows or field-value assertions")
    expected_columns = [*_ir_target_columns(pipeline), *_domain_expected_columns(pipeline)]
    missing.extend(
        f"target column {column}"
        for column in dict.fromkeys(expected_columns)
        if not _target_column_mentioned_in_code(code, column)
    )
    return _format_missing_test_evidence(
        "Pipeline tests must assert transformed and quality-filtered exact output values for the pipeline contract.",
        missing,
    )


def _domain_expected_columns(pipeline: dict[str, object] | None) -> list[str]:
    pipeline_id = str((pipeline or {}).get("pipeline_id") or "").lower()
    if "payment" in pipeline_id:
        return ["payment_id", "order_id", "provider", "payment_status", "refund_status", "net_settled_amount"]
    if "inventory" in pipeline_id:
        return ["sku_id", "warehouse_id", "snapshot_date", "on_hand_quantity"]
    return []
def _tests_cover_production_edge_cases(code: str, pipeline: dict[str, object] | None = None) -> bool:
    asserts_exact_rows = _tests_assert_exact_outputs(code)
    domain_evidence = _domain_edge_case_evidence(code, pipeline)
    return (
        asserts_exact_rows
        and not _tests_are_structural_only(code)
        and _tests_cover_ir_operation_shape(code, pipeline)
        and (("apply_quality_rules" in code and "apply_transformations" in code) or domain_evidence)
    )


def _domain_edge_case_evidence(code: str, pipeline: dict[str, object] | None) -> bool:
    pipeline_id = str((pipeline or {}).get("pipeline_id") or "").lower()
    required_by_domain = {
        "inventory": ["sku_id", "warehouse_id", "snapshot_date", "on_hand_quantity"],
        "payment": ["payment_id", "order_id", "payment_status", "refund_status", "net_settled_amount"],
    }
    for domain, tokens in required_by_domain.items():
        if domain in pipeline_id:
            return "expected_data" in code and all(token in code for token in tokens)
    return False
def _test_edge_case_failure_message(code: str, pipeline: dict[str, object] | None) -> str:
    missing: list[str] = []
    asserts_exact_rows = _tests_assert_exact_outputs(code)
    if not asserts_exact_rows:
        missing.append("exact output assertion such as expected_rows, result_dicts, len(rows) == N plus field-value asserts")
    if "apply_transformations" not in code:
        missing.append("apply_transformations call")
    if "apply_quality_rules" not in code:
        missing.append("apply_quality_rules call")
    if not _tests_cover_ir_operation_shape(code, pipeline):
        missing.append("fixture/assertion evidence for IR operation types")
    return _format_missing_test_evidence(
        "Edge tests must prove representative boundary/null/filter/aggregation/ranking behavior with exact output values.",
        missing,
    )


def _missing_tokens(code: str, tokens: list[str]) -> list[str]:
    return [token for token in tokens if token not in code]


def _format_missing_test_evidence(base_message: str, missing: list[str]) -> str:
    if not missing:
        return base_message
    return f"{base_message} Missing evidence: {', '.join(missing)}."


def _tests_assert_exact_outputs(code: str) -> bool:
    if _tests_are_structural_only(code):
        return False
    if any(
        token in code
        for token in [
            "rows ==",
            "set(rows)",
            "expected_data",
            "expected =",
        ]
    ):
        return True
    has_exact_count = bool(re.search(r"assert\s+len\([^)]+\)\s*==\s*\d+", code))
    has_field_value_assertion = bool(
        re.search(r"assert\s+\w+\[[^\]]+\]\s*\[[\"'][A-Za-z0-9_]+[\"']\]\s*==", code)
    )
    has_filtered_zero_assertion = ".filter(" in code and ".count() == 0" in code
    return (has_exact_count and has_field_value_assertion) or has_filtered_zero_assertion


def _tests_are_structural_only(code: str) -> bool:
    if any(smell in code for smell in STRUCTURAL_TEST_SMELLS):
        return True
    self_comparison_patterns = [
        r"expected_rows\s*=\s*len\(result_dicts\)",
        r"assert\s+final_df\.count\(\)\s*==\s*expected_rows",
        r"assert\s+set\([^)]+columns[^)]*\)\.issubset",
        r"assert\s+all\(output\.count\(\)\s*>=\s*0",
    ]
    return any(re.search(pattern, code) for pattern in self_comparison_patterns)


def _terraform_references_bucket(code: str, bucket_name: object | None, variable_name: str) -> bool:
    if not bucket_name:
        return True
    return str(bucket_name) in code or f"var.{variable_name}" in code


def _terraform_is_native_hcl(code: str) -> bool:
    stripped = code.lstrip()
    if not stripped.startswith("{"):
        return True
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return True
    return not isinstance(parsed, dict) or not any(key in parsed for key in ["terraform", "provider", "resource", "variable"])


def _terraform_dataproc_cluster_has_valid_shape(code: str) -> bool:
    if "google_dataproc_cluster" not in code:
        return False
    starts = list(re.finditer(r'resource\s+"google_dataproc_cluster"\s+"[^"]+"\s+\{', code))
    if not starts:
        return False
    for index, start in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(code)
        next_resource = code.find("\nresource ", start.end(), end)
        body = code[start.end(): next_resource if next_resource != -1 else end]
        if (
            re.search(r"\bcluster_config\s*\{", body) is not None
            and "gce_cluster_config" in body
            and "worker_config" in body
            and ("subnetwork" in body or "subnetwork_uri" in body)
        ):
            return True
    return False


def _tests_define_spark_session_fixture(code: str) -> bool:
    if re.search(r"def\s+\w+\([^)]*\bspark_session\b", code) and not re.search(
        r"@pytest\.fixture[^\n]*\n\s*def\s+spark_session\b",
        code,
    ):
        return False
    if re.search(r"def\s+\w+\([^)]*\bspark\b", code) and "SparkSession" in code and not re.search(
        r"@pytest\.fixture[^\n]*\n\s*def\s+spark\b",
        code,
    ):
        return False
    return True


def _tests_execute_quality_rules(code: str) -> bool:
    executable_lines = "\n".join(
        line
        for line in code.splitlines()
        if not line.lstrip().startswith(("from ", "import ", "def "))
    )
    return bool(
        re.search(r"\bapply_quality_rules\s*\(", executable_lines)
        or re.search(r"\b\w+\.apply_quality_rules\s*\(", executable_lines)
    )


def _tests_use_spark_compatible_typed_fixtures(code: str) -> bool:
    if "TimestampType" in code:
        has_datetime_import = "from datetime import" in code and "datetime" in code
        if not has_datetime_import or re.search(r'["\']\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}["\']', code):
            return False
    if "DateType" in code:
        has_date_import = "from datetime import" in code and "date" in code
        if not has_date_import or re.search(r'["\']\d{4}-\d{2}-\d{2}["\']', code):
            return False
    if "DecimalType" in code:
        has_decimal_import = "from decimal import Decimal" in code or "decimal.Decimal" in code
        decimal_safe_code = re.sub(r"(?:decimal\.)?Decimal\([^)]+\)", "Decimal()", code)
        decimal_safe_code = re.sub(r"['\"][^'\"]*['\"]", '""', decimal_safe_code)
        decimal_rows_use_floats = bool(re.search(r"\b\d+\.\d+\b", decimal_safe_code))
        if not has_decimal_import or decimal_rows_use_floats:
            return False
    return True


def _has_gross_less_than_discount_fixture(code: str) -> bool:
    for match in re.finditer(
        r"(?:decimal\.)?Decimal\([\"'](?P<gross>\d+(?:\.\d+)?)[\"']\)\s*,\s*"
        r"(?:decimal\.)?Decimal\([\"'](?P<discount>\d+(?:\.\d+)?)[\"']\)",
        code,
    ):
        if float(match.group("gross")) < float(match.group("discount")):
            return True
    for match in re.finditer(r"\((?P<values>[^()]+)\)", code):
        numeric_values = [float(value) for value in re.findall(r"\b\d+\.\d+\b", match.group("values"))]
        if len(numeric_values) >= 2 and numeric_values[-2] < numeric_values[-1]:
            return True
    return False


def _has_duplicate_literal_value(code: str) -> bool:
    string_literals = re.findall(r"['\"]([^'\"]+)['\"]", code)
    counts: dict[str, int] = {}
    for value in string_literals:
        counts[value] = counts.get(value, 0) + 1
    return any(count >= 2 for value, count in counts.items() if value and not value.startswith("%"))


def _extract_gcs_bucket_names(text: str) -> set[str]:
    constants = {
        match.group("name"): match.group("value")
        for match in re.finditer(
            r"\b(?P<name>[A-Z][A-Z0-9_]*)\s*=\s*([\"'])(?P<value>[^\"']+)\2",
            text,
        )
    }
    resolved_text = text
    for name, value in constants.items():
        resolved_text = resolved_text.replace(f"{{{name}}}", value)
    return {
        match.group(1)
        for match in re.finditer(r"gs://([^/\"'\s]+)", resolved_text)
        if "{" not in match.group(1) and "}" not in match.group(1)
    }


def _valid_gcs_bucket_name(name: str) -> bool:
    if not 3 <= len(name) <= 63:
        return False
    if "_" in name:
        return False
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*[a-z0-9]", name):
        return False
    if ".." in name or ".-" in name or "-." in name:
        return False
    return True


def _dag_schedule_matches(expected_schedule: str, dag_code: str) -> bool:
    schedules = _extract_dag_schedules(dag_code)
    if not schedules:
        return expected_schedule in dag_code
    normalized_expected = expected_schedule.strip().strip('"\'')
    return any(schedule == normalized_expected for schedule in schedules)


def _extract_dag_schedules(dag_code: str) -> set[str]:
    schedules: set[str] = set()
    patterns = [
        r"\bschedule\s*=\s*([\"'])(?P<value>.+?)\1",
        r"\bschedule_interval\s*=\s*([\"'])(?P<value>.+?)\1",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, dag_code):
            value = match.group("value").strip()
            if value:
                schedules.add(value)
    return schedules


def _filter_logic_region(code: str) -> str:
    start = code.find("def apply_transformations")
    if start == -1:
        return code
    end = code.find("def apply_quality_rules", start)
    return code[start:end if end != -1 else len(code)]


def _nested_get(data: dict, keys: list[str]) -> object | None:
    current: object = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _placeholder_matches(text: str) -> list[str]:
    matches: list[str] = []
    for name, pattern in FORBIDDEN_PLACEHOLDER_PATTERNS:
        if pattern.search(text):
            matches.append(name)
    return matches


def _executes_test_functions_at_import(code: str) -> bool:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for node in tree.body:
        if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
            continue
        function = node.value.func
        if isinstance(function, ast.Name) and function.id.startswith("test_"):
            return True
    return False


def _read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _result(
    check_name: str,
    ok: bool,
    passed_message: str,
    failed_message: str,
    path: Path,
) -> ValidationResult:
    result = ValidationResult(
        check_name=check_name,
        status="PASS" if ok else "FAIL",
        message=passed_message if ok else failed_message,
        path=path.as_posix(),
    )
    if not ok and _is_mvp_advisory_failure(result):
        result.metadata["gate_blocking"] = False
        result.metadata["mvp_advisory"] = True
        result.message = f"{result.message} Advisory in MVP review mode; set AGENT5_STRICT_TEST_COVERAGE_GATE=true to block publication."
    return result
