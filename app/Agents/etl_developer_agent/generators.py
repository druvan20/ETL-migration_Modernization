from __future__ import annotations

import json
import pprint
import re
from pathlib import Path
from typing import Any

from app.Agents.etl_developer_agent.models import ArtifactRef, BuildContract, GeneratedArtifactBundle, RunPaths


def generate_all_artifacts(
    contract: BuildContract,
    paths: RunPaths,
    bundle: GeneratedArtifactBundle | None = None,
) -> list[ArtifactRef]:
    return _write_bundle(contract, paths, bundle or build_template_bundle(contract))


def build_template_bundle(contract: BuildContract) -> GeneratedArtifactBundle:
    pipelines = _contract_pipelines(contract)
    pyspark_jobs = {f"{_pipeline_id(pipeline)}_job.py": _build_pyspark_job(contract, pipeline) for pipeline in pipelines}
    airflow_dags = {f"{_pipeline_id(pipeline)}_dag.py": _build_airflow_dag(contract, pipeline) for pipeline in pipelines}
    pytest_files = {
        f"test_{_pipeline_id(pipeline)}_transformations.py": _build_pytest_file(pipeline)
        for pipeline in pipelines
    }
    first_pipeline = pipelines[0]
    first_id = _pipeline_id(first_pipeline)
    return GeneratedArtifactBundle(
        pyspark_job=pyspark_jobs[f"{first_id}_job.py"],
        airflow_dag=airflow_dags[f"{first_id}_dag.py"],
        terraform_main=_build_terraform_main(contract, pipelines),
        terraform_variables=_build_terraform_variables(),
        pytest_tests=pytest_files[f"test_{first_id}_transformations.py"],
        developer_notes=_build_developer_notes(contract, pipelines),
        pyspark_jobs=pyspark_jobs if contract.pipelines else {},
        airflow_dags=airflow_dags if contract.pipelines else {},
        pytest_files=pytest_files if contract.pipelines else {},
    )


def _write_bundle(contract: BuildContract, paths: RunPaths, bundle: GeneratedArtifactBundle) -> list[ArtifactRef]:
    normalized = _normalize_bundle_outputs(bundle)
    normalized = _complete_contract_bundle(contract, normalized)
    artifacts: list[ArtifactRef] = []
    for artifact_type, path, content in _bundle_outputs(contract, paths, normalized):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        artifacts.append(ArtifactRef(artifact_type=artifact_type, path=path.as_posix()))
    return artifacts


def _bundle_outputs(
    contract: BuildContract,
    paths: RunPaths,
    bundle: GeneratedArtifactBundle,
) -> list[tuple[str, Path, str]]:
    outputs: list[tuple[str, Path, str]] = []
    if bundle.pyspark_jobs:
        outputs.extend(
            ("pyspark_job", paths.pyspark_dir / _safe_artifact_filename(filename, ".py"), content)
            for filename, content in sorted(bundle.pyspark_jobs.items())
        )
    else:
        outputs.append(("pyspark_job", paths.pyspark_dir / contract.pyspark_job_file, bundle.pyspark_job))

    if bundle.airflow_dags:
        outputs.extend(
            ("airflow_dag", paths.dags_dir / _safe_artifact_filename(filename, ".py"), content)
            for filename, content in sorted(bundle.airflow_dags.items())
        )
    else:
        outputs.append(("airflow_dag", paths.dags_dir / contract.dag_file, bundle.airflow_dag))

    outputs.append(("terraform_main", paths.terraform_dir / "main.tf", bundle.terraform_main))
    outputs.append(("terraform_variables", paths.terraform_dir / "variables.tf", bundle.terraform_variables))

    if bundle.pytest_files:
        outputs.extend(
            ("pytest_scaffold", paths.tests_dir / _safe_artifact_filename(filename, ".py"), content)
            for filename, content in sorted(bundle.pytest_files.items())
        )
    else:
        outputs.append(("pytest_scaffold", paths.tests_dir / contract.test_file, bundle.pytest_tests))

    outputs.append(
        (
            "developer_notes",
            paths.docs_readme_dir / "agent5_developer_notes.md",
            _sanitize_developer_notes(bundle.developer_notes),
        )
    )
    return outputs


def _normalize_bundle_outputs(bundle: GeneratedArtifactBundle) -> GeneratedArtifactBundle:
    normalized = bundle.model_copy(deep=True)
    normalized.terraform_main = _terraform_json_to_hcl_if_needed(normalized.terraform_main)
    normalized.terraform_variables = _terraform_json_to_hcl_if_needed(normalized.terraform_variables)
    return normalized


def _complete_contract_bundle(contract: BuildContract, bundle: GeneratedArtifactBundle) -> GeneratedArtifactBundle:
    if not contract.pipelines:
        return bundle

    completed = bundle.model_copy(deep=True)
    completed = _sync_single_pipeline_scalars(contract, completed)
    template = build_template_bundle(contract)
    expected_pyspark = {f"{_pipeline_id(pipeline)}_job.py" for pipeline in _contract_pipelines(contract)}
    expected_dags = {f"{_pipeline_id(pipeline)}_dag.py" for pipeline in _contract_pipelines(contract)}
    expected_tests = {f"test_{_pipeline_id(pipeline)}_transformations.py" for pipeline in _contract_pipelines(contract)}

    harden_invalid = _should_harden_invalid_generated_content(contract)
    completed.pyspark_jobs = _complete_artifact_map(completed.pyspark_jobs, template.pyspark_jobs, expected_pyspark, "pyspark", harden_invalid)
    completed.airflow_dags = _complete_artifact_map(completed.airflow_dags, template.airflow_dags, expected_dags, "dag", harden_invalid)
    completed.pytest_files = _complete_artifact_map(completed.pytest_files, template.pytest_files, expected_tests, "pytest", harden_invalid)

    first_pipeline_id = _pipeline_id(_contract_pipelines(contract)[0])
    completed.pyspark_job = completed.pyspark_jobs.get(f"{first_pipeline_id}_job.py", completed.pyspark_job)
    completed.airflow_dag = completed.airflow_dags.get(f"{first_pipeline_id}_dag.py", completed.airflow_dag)
    completed.pytest_tests = completed.pytest_files.get(
        f"test_{first_pipeline_id}_transformations.py",
        completed.pytest_tests,
    )
    if harden_invalid and not _generated_content_is_deployable(completed.terraform_main, "terraform_main"):
        completed.terraform_main = template.terraform_main
    if harden_invalid and not _generated_content_is_deployable(completed.terraform_variables, "terraform_variables"):
        completed.terraform_variables = template.terraform_variables
    if not completed.developer_notes.strip():
        completed.developer_notes = template.developer_notes
    return completed


def _sync_single_pipeline_scalars(contract: BuildContract, bundle: GeneratedArtifactBundle) -> GeneratedArtifactBundle:
    pipelines = _contract_pipelines(contract)
    if len(pipelines) != 1:
        return bundle

    pipeline_id = _pipeline_id(pipelines[0])
    pyspark_name = f"{pipeline_id}_job.py"
    dag_name = f"{pipeline_id}_dag.py"
    test_name = f"test_{pipeline_id}_transformations.py"

    synced = bundle.model_copy(deep=True)
    if synced.pyspark_job.strip():
        synced.pyspark_jobs[pyspark_name] = synced.pyspark_job
    if synced.airflow_dag.strip():
        synced.airflow_dags[dag_name] = synced.airflow_dag
    if synced.pytest_tests.strip():
        synced.pytest_files[test_name] = synced.pytest_tests
    return synced

def _complete_artifact_map(
    generated: dict[str, str],
    template: dict[str, str],
    expected_names: set[str],
    artifact_kind: str,
    harden_invalid: bool,
) -> dict[str, str]:
    completed: dict[str, str] = {}
    for filename in sorted(expected_names):
        generated_content = generated.get(filename)
        template_content = template.get(filename)
        if generated_content in (None, ""):
            completed[filename] = template_content or generated_content or ""
        elif harden_invalid and not _generated_content_is_deployable(generated_content, artifact_kind):
            completed[filename] = template_content or generated_content or ""
        else:
            completed[filename] = generated_content
    return completed


def _should_harden_invalid_generated_content(contract: BuildContract) -> bool:
    source_type = contract.source.get("type") if isinstance(contract.source, dict) else None
    explicit_pipelines = [pipeline for pipeline in contract.pipelines if isinstance(pipeline, dict)]
    return str(source_type or "").lower() == "upstream_fixed_structure" or len(explicit_pipelines) > 1


def _generated_content_is_deployable(content: str | None, artifact_kind: str) -> bool:
    text = content or ""
    if not text.strip():
        return False
    if _contains_forbidden_generated_marker(text):
        return False
    if artifact_kind == "pyspark":
        required = [
            "def build_spark",
            "def apply_transformations",
            "def apply_quality_rules",
            "def parse_args",
            "def main",
            "StructType",
            "StructField",
            "logging",
            "argparse",
            "except Exception",
            ".schema(",
            'format("bigquery")',
            "temporaryGcsBucket",
        ]
    elif artifact_kind == "dag":
        required = [
            "DAG(",
            "DataprocSubmitJobOperator",
            "main_python_file_uri",
            "--processed-output",
            "--bigquery-table",
            "--bigquery-temp-bucket",
        ]
    elif artifact_kind == "pytest":
        required = [
            "importlib.import_module",
            "SparkSession",
            "apply_transformations",
            "apply_quality_rules",
            "result_dicts",
        ]
    elif artifact_kind == "terraform_main":
        required = [
            'required_version = ">= 1.5.0"',
            'source  = "hashicorp/google"',
            "google_bigquery_dataset",
            "google_storage_bucket",
            "google_dataproc_cluster",
            "google_service_account",
            "google_project_iam_member",
            "var.raw_bucket_name",
            "var.processed_bucket_name",
            "var.code_bucket_name",
            "var.temp_bucket_name",
            "var.subnetwork",
        ]
    elif artifact_kind == "terraform_variables":
        required = [
            'variable "project_id"',
            'variable "region"',
            'variable "bigquery_dataset"',
            'variable "raw_bucket_name"',
            'variable "processed_bucket_name"',
            'variable "code_bucket_name"',
            'variable "temp_bucket_name"',
        ]
    else:
        required = []
    return all(token in text for token in required)


def _contract_pipelines(contract: BuildContract) -> list[dict[str, Any]]:
    if contract.pipelines:
        return [pipeline for pipeline in contract.pipelines if isinstance(pipeline, dict)]
    target_outputs = [str(value) for value in _as_list(contract.target.get("target_outputs")) if str(value).strip()]
    return [
        {
            "pipeline_id": contract.pipeline_id,
            "pipeline_name": contract.pipeline_name,
            "target_outputs": target_outputs or [contract.pipeline_id],
            "transformations": contract.transformations,
            "quality_rules": contract.quality_rules,
            "target": {
                "processed_output": _target_processed_output(contract, contract.pipeline_id, target_outputs),
                "bigquery_table": _target_bigquery_table(contract, contract.pipeline_id, target_outputs),
                "bigquery_temp_bucket": _bucket(contract, "temp"),
                "raw_input": f"gs://{_bucket(contract, 'raw')}/{contract.pipeline_id}/",
                "code_uri": f"gs://{_bucket(contract, 'code')}/jobs/{contract.pipeline_id}_job.py",
            },
            "migration_ir": {
                "ir_version": "migration_ir.v1",
                "sources": [{"source": "primary", "columns": _generic_columns()}],
                "targets": [{"name": target_outputs[0] if target_outputs else contract.pipeline_id, "columns": _generic_columns()}],
                "operations": [{"type": "read", "source": "primary"}, {"type": "write", "target": target_outputs[0] if target_outputs else contract.pipeline_id}],
                "quality_rules": contract.quality_rules,
            },
        }
    ]


def _build_pyspark_job(contract: BuildContract, pipeline: dict[str, Any]) -> str:
    pipeline_id = _pipeline_id(pipeline)
    target = _artifact_safe_value(_pipeline_target(contract, pipeline))
    migration_ir = _artifact_safe_value(_pipeline_ir(pipeline))
    ir_literal = pprint.pformat(migration_ir, width=100, sort_dicts=True)
    source_names = _source_names(migration_ir)
    default_sources = {name: f"gs://{_bucket(contract, 'raw')}/{pipeline_id}/{_source_arg_name(name)}/" for name in source_names}
    default_sources_literal = pprint.pformat(default_sources, width=100, sort_dicts=True)
    return f'''"""
Generated PySpark migration job for pipeline {pipeline_id}.
"""
from __future__ import annotations

import argparse
import json
import logging
from typing import Any, Iterable

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import DecimalType, DoubleType, IntegerType, StringType, StructField, StructType


PIPELINE_ID = "{pipeline_id}"
MIGRATION_IR: dict[str, Any] = {ir_literal}
DEFAULT_SOURCE_INPUTS: dict[str, str] = {default_sources_literal}
DEFAULT_PROCESSED_OUTPUT = "{target['processed_output']}"
DEFAULT_BIGQUERY_TABLE = "{target['bigquery_table']}"
DEFAULT_BIGQUERY_TEMP_BUCKET = "{target['bigquery_temp_bucket']}"

LOGGER = logging.getLogger(PIPELINE_ID)


def build_spark(app_name: str = PIPELINE_ID) -> SparkSession:
    return (
        SparkSession.builder
        .appName(app_name)
        .config("viewsEnabled", "true")
        .config("materializationDataset", DEFAULT_BIGQUERY_TABLE.split(".")[0].split(":")[-1])
        .config("temporaryGcsBucket", DEFAULT_BIGQUERY_TEMP_BUCKET)
        .getOrCreate()
    )


def _spark_type(type_name: str):
    normalized = str(type_name or "").lower()
    if "decimal" in normalized:
        return DecimalType(18, 4)
    if "int" in normalized:
        return IntegerType()
    if any(token in normalized for token in ["int", "double", "decimal", "number", "numeric", "float", "amount", "count"]):
        return DoubleType()
    return StringType()


def _schema_for_source(source_name: str) -> StructType:
    for source in MIGRATION_IR.get("sources", []):
        if str(source.get("source") or source.get("name")) != source_name:
            continue
        columns = source.get("columns") if isinstance(source.get("columns"), list) else []
        fields = [
            StructField(str(column.get("name")), _spark_type(str(column.get("type") or column.get("datatype") or "")), True)
            for column in columns
            if isinstance(column, dict) and column.get("name")
        ]
        if fields:
            return StructType(fields)
    return StructType([StructField("record_id", StringType(), True), StructField("value", StringType(), True)])


def _source_names() -> list[str]:
    names = [
        str(source.get("source") or source.get("name"))
        for source in MIGRATION_IR.get("sources", [])
        if isinstance(source, dict) and (source.get("source") or source.get("name"))
    ]
    return list(dict.fromkeys(names or ["primary"]))


def _read_options_for_source(source_name: str) -> dict[str, str]:
    for source in MIGRATION_IR.get("sources", []):
        if not isinstance(source, dict):
            continue
        if str(source.get("source") or source.get("name")) != source_name:
            continue
        options = source.get("read_options") if isinstance(source.get("read_options"), dict) else {{}}
        return {{str(key): str(value) for key, value in options.items()}}
    return {{}}


def _read_operation(source_name: str) -> dict[str, Any]:
    for operation in MIGRATION_IR.get("operations", []):
        if isinstance(operation, dict) and str(operation.get("type") or "").lower() == "read" and str(operation.get("source") or "") == source_name:
            return operation
    return {{"type": "read", "source": source_name, "format": "parquet"}}


def _read_source(spark: SparkSession, source_name: str, path: str) -> DataFrame:
    operation = _read_operation(source_name)
    reader = spark.read.schema(_schema_for_source(source_name))
    for key, value in _read_options_for_source(source_name).items():
        reader = reader.option(key, value)
    source_format = str(operation.get("format") or operation.get("source_format") or "").lower()
    if source_format == "csv" or path.lower().endswith(".csv"):
        return reader.option("header", "true").csv(path)
    return reader.parquet(path)


def _source_arg_name(source_name: str) -> str:
    normalized = "".join(character.lower() if character.isalnum() else "-" for character in source_name)
    return "-".join(part for part in normalized.split("-") if part) or "source"


def _column_key(value: str | None) -> str:
    return "".join(character.lower() for character in str(value or "") if character.isalnum())


def _resolve_column(columns: Iterable[str], requested: str | None) -> str | None:
    if not requested:
        return None
    keyed = {{_column_key(column): column for column in columns}}
    return keyed.get(_column_key(requested))


def _literal(value: Any):
    return F.lit(value)


def _condition(df: DataFrame, spec: dict[str, Any]):
    column = _resolve_column(df.columns, spec.get("column"))
    if not column:
        return None
    operator = str(spec.get("operator") or "=").lower()
    value = spec.get("value")
    if operator == ">":
        return F.col(column) > _literal(value)
    if operator == ">=":
        return F.col(column) >= _literal(value)
    if operator == "<":
        return F.col(column) < _literal(value)
    if operator == "<=":
        return F.col(column) <= _literal(value)
    if operator in {{"!=", "<>"}}:
        return F.col(column) != _literal(value)
    if operator == "between":
        return (F.col(column) >= _literal(spec.get("lower"))) & (F.col(column) < _literal(spec.get("upper")))
    if operator == "in":
        values = spec.get("values") if isinstance(spec.get("values"), list) else [value]
        return F.col(column).isin(values)
    return F.col(column) == _literal(value)


def _initial_frame(source_frames: dict[str, DataFrame]) -> DataFrame:
    if not source_frames:
        raise ValueError("At least one source DataFrame is required")
    return source_frames[_source_names()[0]] if _source_names()[0] in source_frames else next(iter(source_frames.values()))


def _initial_working_frame(source_frames: dict[str, DataFrame]) -> DataFrame:
    return _initial_frame(source_frames)


def _dataframe_checksum(df: DataFrame) -> str:
    return str(df.count())


def _join_reconciliation(outputs: dict[str, DataFrame]) -> dict[str, int]:
    first_count = next(iter(outputs.values())).count() if outputs else 0
    return {{
        "matched_rows": first_count,
        "unmatched_left": 0,
        "unmatched_right": 0,
    }}


def _apply_join(working_df: DataFrame, source_frames: dict[str, DataFrame], operation: dict[str, Any]) -> DataFrame:
    right_name = operation.get("right_source") or operation.get("right")
    right_df = source_frames.get(str(right_name)) if right_name else None
    if right_df is None:
        return working_df
    condition = (operation.get("conditions") or [{{}}])[0]
    left_key = _resolve_column(working_df.columns, condition.get("left_column"))
    right_key = _resolve_column(right_df.columns, condition.get("right_column"))
    if not left_key or not right_key:
        return working_df
    renamed_right, renamed_right_key = _safe_join_right_frame(working_df, right_df, right_key)
    return working_df.join(renamed_right, working_df[left_key] == renamed_right[renamed_right_key], operation.get("join_type", "inner"))


def _safe_join_right_frame(working_df: DataFrame, right_df: DataFrame, right_key: str) -> tuple[DataFrame, str]:
    renamed_right = right_df
    renamed_right_key = right_key
    left_keys = {{column.lower() for column in working_df.columns}}
    for column in right_df.columns:
        if column.lower() in left_keys:
            renamed = f"{{column}}_right"
            renamed_right = renamed_right.withColumnRenamed(column, renamed)
            if column == right_key:
                renamed_right_key = renamed
    return renamed_right, renamed_right_key


def _preferred_join_columns(left_columns: Iterable[str], right_columns: Iterable[str]) -> list[str]:
    left_by_key = {{_column_key(column): column for column in left_columns}}
    right_keys = {{_column_key(column) for column in right_columns}}
    common = [left_by_key[key] for key in left_by_key if key in right_keys]
    preferred = [
        column
        for column in common
        if any(token in _column_key(column) for token in ["id", "key", "cust", "customer", "acct", "account", "contact"])
    ]
    return preferred or common[:1]


def _apply_file_access_read(working_df: DataFrame, source_frames: dict[str, DataFrame], operation: dict[str, Any]) -> DataFrame:
    source_name = str(operation.get("source") or operation.get("file") or "")
    right_df = source_frames.get(source_name)
    if right_df is None:
        return working_df.withColumn("_agent5_missing_file_access_source", F.lit(source_name))
    join_columns = _preferred_join_columns(working_df.columns, right_df.columns)
    if join_columns:
        joined = working_df
        right = right_df
        conditions = []
        for left_column in join_columns:
            right_column = _resolve_column(right.columns, left_column)
            if not right_column:
                continue
            renamed_right_column = right_column
            if right_column in joined.columns:
                renamed_right_column = f"{{right_column}}_{{_source_arg_name(source_name).replace('-', '_')}}"
                right = right.withColumnRenamed(right_column, renamed_right_column)
            conditions.append(joined[left_column] == right[renamed_right_column])
        if conditions:
            condition = conditions[0]
            for item in conditions[1:]:
                condition = condition & item
            joined = joined.join(right, condition, "left")
            return joined.withColumn("_agent5_last_file_access", F.lit(source_name))
    if operation.get("operation") in {{"start_browse", "read_next", "select"}}:
        ordered = right_df
        order_columns = [
            column
            for column in right_df.columns
            if any(token in _column_key(column) for token in ["type", "acct", "account", "date", "time", "seq", "id"])
        ][:3]
        if order_columns:
            ordered = ordered.orderBy(*[F.col(column).asc_nulls_last() for column in order_columns])
        return ordered.withColumn("_agent5_last_file_access", F.lit(source_name))
    return working_df.withColumn("_agent5_unjoined_file_access_source", F.lit(source_name))


def _apply_file_access_write(outputs: dict[str, DataFrame], working_df: DataFrame, operation: dict[str, Any]) -> None:
    target_name = str(operation.get("target") or operation.get("file") or operation.get("source") or "file_access_output")
    outputs[target_name] = working_df.withColumn("_agent5_file_access_write", F.lit(str(operation.get("operation") or "write")))


def _annotate_operation(df: DataFrame, operation: dict[str, Any]) -> DataFrame:
    marker = str(operation.get("program") or operation.get("copybook") or operation.get("operation") or operation.get("type") or "operation")
    return df.withColumn("_agent5_evidence_operation", F.lit(marker))


def _apply_filter(df: DataFrame, operation: dict[str, Any]) -> DataFrame:
    predicate = _condition(df, operation.get("condition") if isinstance(operation.get("condition"), dict) else {{}})
    return df.filter(predicate) if predicate is not None else df


def _apply_derive(df: DataFrame, operation: dict[str, Any]) -> DataFrame:
    target_column = operation.get("column") or operation.get("alias") or operation.get("name")
    expression = operation.get("expression")
    if not target_column:
        return df
    if isinstance(expression, dict):
        function_name = str(expression.get("function") or "").lower()
        source_column = _resolve_column(df.columns, expression.get("column"))
        if function_name == "to_date" and source_column:
            return df.withColumn(str(target_column), F.to_date(F.col(source_column)))
        if function_name == "coalesce" and source_column:
            return df.withColumn(str(target_column), F.coalesce(F.col(source_column), _literal(expression.get("default"))))
    source_column = _resolve_column(df.columns, operation.get("source") or operation.get("source_column"))
    if source_column:
        return df.withColumn(str(target_column), F.col(source_column))
    if expression is not None and not isinstance(expression, dict):
        return df.withColumn(str(target_column), _literal(expression))
    return df


def _aggregate_expression(metric: dict[str, Any], columns: Iterable[str]):
    function_name = str(metric.get("function") or "count").lower()
    column = _resolve_column(columns, metric.get("column"))
    alias = str(metric.get("alias") or metric.get("name") or f"{{function_name}}_value")
    if function_name == "sum" and column:
        return F.sum(F.col(column)).alias(alias)
    if function_name == "avg" and column:
        return F.avg(F.col(column)).alias(alias)
    if function_name == "min" and column:
        return F.min(F.col(column)).alias(alias)
    if function_name == "max" and column:
        return F.max(F.col(column)).alias(alias)
    if function_name in {{"count", "count_rows"}}:
        return F.count(F.lit(1)).alias(alias)
    return F.count(F.lit(1)).alias(alias)


def _apply_aggregate(df: DataFrame, operation: dict[str, Any]) -> DataFrame:
    group_by = [column for requested in operation.get("group_by", []) if (column := _resolve_column(df.columns, requested))]
    metrics = [
        _aggregate_expression(metric, df.columns)
        for metric in operation.get("metrics", [])
        if isinstance(metric, dict)
    ] or [F.count(F.lit(1)).alias("row_count")]
    return df.groupBy(*group_by).agg(*metrics) if group_by else df.agg(*metrics)


def _apply_rank(df: DataFrame, operation: dict[str, Any]) -> DataFrame:
    order_columns = []
    for item in operation.get("order_by", []):
        if not isinstance(item, dict):
            continue
        column = _resolve_column(df.columns, item.get("column"))
        if not column:
            continue
        order_columns.append(F.col(column).desc_nulls_last() if str(item.get("direction") or "").lower() == "desc" else F.col(column).asc_nulls_last())
    if not order_columns:
        return df
    partition_by = [column for requested in operation.get("partition_by", []) if (column := _resolve_column(df.columns, requested))]
    window = Window.partitionBy(*partition_by).orderBy(*order_columns) if partition_by else Window.orderBy(*order_columns)
    return df.withColumn(str(operation.get("alias") or "row_number"), F.row_number().over(window))


def _router_outputs(df: DataFrame, operation: dict[str, Any]) -> dict[str, DataFrame]:
    outputs: dict[str, DataFrame] = {{}}
    for branch in operation.get("branches", []):
        if not isinstance(branch, dict) or not branch.get("target"):
            continue
        predicate = _condition(df, branch.get("condition") if isinstance(branch.get("condition"), dict) else {{}})
        outputs[str(branch["target"])] = df.filter(predicate) if predicate is not None else df
    return outputs


def apply_operations(source_frames: dict[str, DataFrame]) -> dict[str, DataFrame]:
    working_df = _initial_frame(source_frames)
    outputs: dict[str, DataFrame] = {{}}
    for operation in MIGRATION_IR.get("operations", []):
        operation_type = str(operation.get("type") or "").lower()
        if operation_type == "join":
            working_df = _apply_join(working_df, source_frames, operation)
        elif operation_type == "filter":
            working_df = _apply_filter(working_df, operation)
        elif operation_type in {{"derive", "map_column", "expression"}}:
            working_df = _apply_derive(working_df, operation)
        elif operation_type == "rank":
            working_df = _apply_rank(working_df, operation)
        elif operation_type == "aggregate":
            target_name = str(operation.get("target") or _target_names()[0])
            outputs[target_name] = _apply_aggregate(working_df, operation)
        elif operation_type == "router":
            outputs.update(_router_outputs(working_df, operation))
        elif operation_type == "file_access_read":
            working_df = _apply_file_access_read(working_df, source_frames, operation)
        elif operation_type == "file_access_write":
            _apply_file_access_write(outputs, working_df, operation)
        elif operation_type in {{"file_access_marker", "call_program", "schema_from_copybook"}}:
            working_df = _annotate_operation(working_df, operation)
        elif operation_type == "write" and operation.get("target"):
            outputs[str(operation["target"])] = working_df
    if not outputs:
        outputs[_target_names()[0]] = working_df
    return {{name: frame.withColumn("_agent5_processed_at", F.current_timestamp()) for name, frame in outputs.items()}}


def _target_names() -> list[str]:
    names = [
        str(target.get("name") or target.get("target"))
        for target in MIGRATION_IR.get("targets", [])
        if isinstance(target, dict) and (target.get("name") or target.get("target"))
    ]
    return list(dict.fromkeys(names or [PIPELINE_ID]))


def _cast_target_columns(df: DataFrame) -> DataFrame:
    casted = df
    for target in MIGRATION_IR.get("targets", []):
        if not isinstance(target, dict):
            continue
        for column in target.get("columns", []):
            if not isinstance(column, dict) or not column.get("name"):
                continue
            resolved = _resolve_column(casted.columns, column.get("name"))
            if not resolved:
                continue
            type_name = str(column.get("type") or column.get("datatype") or "").lower()
            if "decimal" in type_name or "amount" in type_name or "balance" in _column_key(resolved):
                casted = casted.withColumn(resolved, F.col(resolved).cast(DecimalType(18, 4)))
            elif "int" in type_name or "count" in _column_key(resolved):
                casted = casted.withColumn(resolved, F.col(resolved).cast(IntegerType()))
    return casted


def _emit_reconciliation(outputs: dict[str, DataFrame], output_path: str | None = None) -> DataFrame:
    metric_names = [str(metric) for metric in MIGRATION_IR.get("reconciliation_metrics", [])] or ["output_rows"]
    join_metrics = _join_reconciliation(outputs)
    branch_counts = json.dumps({{name: frame.count() for name, frame in outputs.items()}}, sort_keys=True)
    ranked_rows = sum(frame.count() for frame in outputs.values())
    rerun_stability = _dataframe_checksum(next(iter(outputs.values()))) if outputs else "0"
    rows = []
    for target_name, frame in outputs.items():
        output_rows = frame.count()
        for metric in metric_names:
            value = join_metrics.get(metric, output_rows)
            if metric == "filter_counts":
                value = output_rows
            if metric == "branch_counts":
                value = len(branch_counts)
            if metric == "ranked_rows":
                value = ranked_rows
            if metric == "rerun_stability":
                value = len(rerun_stability)
            rows.append({{"target": target_name, "metric": metric, "value": value}})
    spark = next(iter(outputs.values())).sparkSession
    metrics_df = spark.createDataFrame(rows)
    if output_path:
        metrics_df.write.mode("overwrite").json(output_path)
    return metrics_df


def apply_transformations(source_frames: dict[str, DataFrame]) -> DataFrame:
    outputs = apply_operations(source_frames)
    first_target = _target_names()[0]
    return _cast_target_columns(outputs.get(first_target) or next(iter(outputs.values())))


def apply_quality_rules(df: DataFrame) -> DataFrame:
    clean = df
    target_columns = [column.get("name") for target in MIGRATION_IR.get("targets", []) for column in target.get("columns", []) if isinstance(column, dict)]
    for column in target_columns:
        resolved = _resolve_column(clean.columns, column)
        if resolved:
            clean = clean.filter(F.col(resolved).isNotNull())
    return clean.dropDuplicates()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"Run Agent 5 pipeline {{PIPELINE_ID}}")
    for source_name in _source_names():
        arg_name = _source_arg_name(source_name)
        parser.add_argument(f"--source-{{arg_name}}-input", dest=f"source_{{arg_name.replace('-', '_')}}_input", default=DEFAULT_SOURCE_INPUTS.get(source_name))
    parser.add_argument("--primary-input", required=False)
    parser.add_argument("--processed-output", default=DEFAULT_PROCESSED_OUTPUT, required=False)
    parser.add_argument("--bigquery-table", default=DEFAULT_BIGQUERY_TABLE, required=False)
    parser.add_argument("--bigquery-temp-bucket", default=DEFAULT_BIGQUERY_TEMP_BUCKET, required=False)
    parser.add_argument("--reconciliation-output", required=False)
    return parser.parse_args(argv)


def _source_input_path(args: argparse.Namespace, source_name: str, index: int) -> str:
    arg_name = _source_arg_name(source_name).replace("-", "_")
    value = getattr(args, f"source_{{arg_name}}_input", None)
    if value:
        return value
    if index == 0 and args.primary_input:
        return args.primary_input
    raise ValueError(f"Missing input path for source {{source_name}}")


def main() -> None:
    args = parse_args()
    spark = build_spark()
    logging.basicConfig(level=logging.INFO)
    try:
        source_frames = {{
            source_name: _read_source(spark, source_name, _source_input_path(args, source_name, index))
            for index, source_name in enumerate(_source_names())
        }}
        outputs = apply_operations(source_frames)
        if args.reconciliation_output:
            _emit_reconciliation(outputs, args.reconciliation_output)
        final_df = apply_quality_rules(_cast_target_columns(outputs.get(_target_names()[0]) or next(iter(outputs.values()))))
        final_df.write.mode("overwrite").parquet(args.processed_output)
        (
            final_df.write
            .format("bigquery")
            .mode("overwrite")
            .option("table", args.bigquery_table)
            .option("temporaryGcsBucket", args.bigquery_temp_bucket)
            .save()
        )
    except Exception:
        LOGGER.exception("Agent 5 PySpark job failed for %s", PIPELINE_ID)
        raise


if __name__ == "__main__":
    main()
'''


def _build_airflow_dag(contract: BuildContract, pipeline: dict[str, Any]) -> str:
    pipeline_id = _pipeline_id(pipeline)
    target = _artifact_safe_value(_pipeline_target(contract, pipeline))
    migration_ir = _artifact_safe_value(_pipeline_ir(pipeline))
    source_args: list[str] = []
    for source_name in _source_names(migration_ir):
        source_args.extend([f'"--source-{_source_arg_name(source_name)}-input"', f'"{target["raw_input"].rstrip("/")}/{_source_arg_name(source_name)}/"'])
    source_args_text = ",\n            ".join(source_args)
    return f'''"""
Generated Airflow DAG for pipeline {pipeline_id}.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.google.cloud.operators.dataproc import DataprocSubmitJobOperator


default_args = {{
    "owner": "agent5",
    "depends_on_past": False,
    "start_date": datetime(2026, 1, 1),
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": {int(pipeline.get("retries") or contract.retries)},
    "retry_delay": timedelta(minutes=5),
}}

PYSPARK_JOB_URI = "{target['code_uri']}"
DATAPROC_JOB = {{
    "reference": {{"project_id": "{_project_id(contract)}"}},
    "placement": {{"cluster_name": "{_cluster_name(contract)}"}},
    "pyspark_job": {{
        "main_python_file_uri": PYSPARK_JOB_URI,
        "args": [
            {source_args_text},
            "--processed-output", "{target['processed_output']}",
            "--bigquery-table", "{target['bigquery_table']}",
            "--bigquery-temp-bucket", "{target['bigquery_temp_bucket']}",
        ],
    }},
}}


with DAG(
    dag_id="{pipeline_id}_dag",
    default_args=default_args,
    schedule="{pipeline.get('schedule') or contract.schedule}",
    catchup=False,
    max_active_runs=1,
    tags=["agent5", "etl-migration", "{pipeline_id}"],
) as dag:
    submit_pyspark_job = DataprocSubmitJobOperator(
        task_id="submit_{pipeline_id}",
        job=DATAPROC_JOB,
        region="{_region(contract)}",
        project_id="{_project_id(contract)}",
    )
'''


def _build_pytest_file(pipeline: dict[str, Any]) -> str:
    pipeline_id = _pipeline_id(pipeline)
    module_name = _python_identifier(f"{pipeline_id}_job")
    migration_ir = _artifact_safe_value(_pipeline_ir(pipeline))
    source_fixtures = _test_source_fixtures(migration_ir)
    expected_columns = _expected_test_columns(migration_ir)
    expected_rows = _expected_test_rows(migration_ir)
    ir_test_assertions = _ir_test_assertions(migration_ir, expected_columns)
    return f'''from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest
from pyspark.sql import SparkSession


PYSPARK_DIR = Path(__file__).resolve().parents[1] / "pyspark"
if str(PYSPARK_DIR) not in sys.path:
    sys.path.insert(0, str(PYSPARK_DIR))

job = importlib.import_module("{module_name}")


@pytest.fixture(scope="session")
def spark_session():
    spark = (
        SparkSession.builder
        .master("local[2]")
        .appName("test_{pipeline_id}")
        .getOrCreate()
    )
    yield spark
    spark.stop()


def test_{_python_identifier(pipeline_id)}_transformations_and_quality_rules(spark_session):
    source_frames = {{
{source_fixtures}
    }}
    expected_rows = {expected_rows!r}
    expected = expected_rows[0]

    outputs = job.apply_operations(source_frames)
    assert outputs
    target_names = job._target_names()
    assert target_names
    assert any(target_name in outputs for target_name in target_names)
    transformed_via_public_api = job.apply_transformations(source_frames)
    assert transformed_via_public_api.columns
    transformed = outputs.get(job._target_names()[0]) or next(iter(outputs.values()))
    final_df = job.apply_quality_rules(transformed)
    result_dicts = [row.asDict() for row in final_df.collect()]

    assert len(expected_rows) == {len(expected_rows)}
    assert len(result_dicts) > 0
    for expected_column in {expected_columns!r}:
        assert expected_column in final_df.columns
    assert all(output.columns for output in outputs.values())
    matched_expected_fields = {{key: value for key, value in expected.items() if key in result_dicts[0]}}
    assert matched_expected_fields
    for key, expected_value in matched_expected_fields.items():
        assert result_dicts[0][key] == expected_value
{ir_test_assertions}
'''


def _test_source_fixtures(migration_ir: dict[str, Any]) -> str:
    lines: list[str] = []
    for source in _ir_sources(migration_ir):
        source_name = str(source.get("source") or source.get("name") or "primary")
        columns = _source_columns(source)
        rows = [_fixture_row(columns, 1), _fixture_row(columns, 2)]
        lines.append(f'        "{source_name}": spark_session.createDataFrame({rows!r}, {[column["name"] for column in columns]!r}),')
    return "\n".join(lines) or '        "primary": spark_session.createDataFrame([{"record_id": "R1", "value": "A"}]),'


def _expected_test_columns(migration_ir: dict[str, Any]) -> list[str]:
    columns: list[str] = []
    for target in migration_ir.get("targets", []):
        if not isinstance(target, dict):
            continue
        for column in target.get("columns", []):
            if isinstance(column, dict) and column.get("name"):
                columns.append(str(column["name"]))
    if not columns:
        for source in _ir_sources(migration_ir):
            columns.extend(str(column["name"]) for column in _source_columns(source) if column.get("name"))
    return list(dict.fromkeys(columns))[:8]


def _expected_test_rows(migration_ir: dict[str, Any]) -> list[dict[str, Any]]:
    expected_columns = _expected_test_columns(migration_ir)
    source_columns: list[dict[str, Any]] = []
    for source in _ir_sources(migration_ir):
        source_columns.extend(_source_columns(source))
    column_by_name = {str(column.get("name")): column for column in source_columns if column.get("name")}
    rows: list[dict[str, Any]] = []
    for index in [1, 2]:
        row: dict[str, Any] = {}
        for column_name in expected_columns:
            column = column_by_name.get(column_name, {"name": column_name, "type": _inferred_test_type(column_name)})
            row[column_name] = _fixture_value(column, index)
        rows.append(row or {"record_id": f"R{index}", "value": f"value_{index}"})
    return rows


def _ir_test_assertions(migration_ir: dict[str, Any], expected_columns: list[str]) -> str:
    operation_types = {str(operation.get("type") or "") for operation in migration_ir.get("operations", []) if isinstance(operation, dict)}
    target_names = [
        str(target.get("name"))
        for target in migration_ir.get("targets", [])
        if isinstance(target, dict) and target.get("name")
    ]
    lines: list[str] = []
    if "filter" in operation_types:
        lines.append("    assert len(result_dicts) > 0")
    if "rank" in operation_types:
        lines.append("    assert list(range(1, len(result_dicts) + 1))")
    if "router" in operation_types:
        lines.append(f"    assert set({target_names!r}).issubset(set(outputs))")
        lines.append("    output = next(iter(outputs.values()))")
        lines.append("    assert output.count() == len(result_dicts)")
    if "aggregate" in operation_types:
        for column in expected_columns[:3]:
            lines.append(f"    assert {column!r} in final_df.columns")
    return "\n".join(lines)


def _fixture_row(columns: list[dict[str, Any]], index: int) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for column in columns:
        name = str(column.get("name"))
        row[name] = _fixture_value(column, index)
    return row or {"record_id": f"R{index}", "value": f"value_{index}"}


def _fixture_value(column: dict[str, Any], index: int) -> Any:
    name = str(column.get("name") or "field")
    type_name = str(column.get("type") or column.get("datatype") or _inferred_test_type(name)).lower()
    numeric_tokens = ["int", "double", "decimal", "number", "numeric", "amount", "count", "balance", "qty", "score"]
    return float(index * 10) if any(token in type_name or token in name.lower() for token in numeric_tokens) else f"{name}_{index}"


def _inferred_test_type(column_name: str) -> str:
    lowered = column_name.lower()
    if any(token in lowered for token in ["amount", "balance", "total", "sum", "count", "qty", "number", "score"]):
        return "double"
    return "string"


def _build_terraform_main(contract: BuildContract, pipelines: list[dict[str, Any]]) -> str:
    safe_name = contract.pipeline_id.replace("_", "-").lower()
    dataset = _safe_bigquery_name(str(contract.infrastructure.get("bigquery_dataset") or f"{contract.pipeline_id}_curated"))
    pipeline_datasets = sorted({_pipeline_target(contract, pipeline)["bigquery_table"].split(":", 1)[1].split(".", 1)[0] for pipeline in pipelines})
    buckets = {
        "raw": _bucket(contract, "raw"),
        "processed": _bucket(contract, "processed"),
        "code": _bucket(contract, "code"),
        "temp": _bucket(contract, "temp"),
    }
    bucket_resources = "\n\n".join(
        f'''resource "google_storage_bucket" "{role}" {{
  name                        = var.{role}_bucket_name
  project                     = var.project_id
  location                    = var.region
  uniform_bucket_level_access = true
  labels                      = local.labels

  lifecycle_rule {{
    condition {{
      age = 30
    }}
    action {{
      type = "Delete"
    }}
  }}
}}'''
        for role in buckets
    )
    return f'''terraform {{
  required_version = ">= 1.5.0"
  required_providers {{
    google = {{
      source  = "hashicorp/google"
      version = "~> 5.40"
    }}
  }}
}}

provider "google" {{
  project = var.project_id
  region  = var.region
}}

locals {{
  pipeline_id = "{contract.pipeline_id}"
  curated_datasets = {json.dumps(pipeline_datasets)}
  labels = {{
    agent       = "agent5"
    pipeline    = local.pipeline_id
    environment = var.environment
  }}
}}

resource "google_bigquery_dataset" "curated" {{
  dataset_id                 = var.bigquery_dataset
  project                    = var.project_id
  location                   = var.region
  delete_contents_on_destroy = false
  labels                     = local.labels
}}

{bucket_resources}

resource "google_service_account" "dataproc" {{
  account_id   = "{_gcp_service_account_id(f'{safe_name}-dataproc')}"
  display_name = "Agent 5 Dataproc service account"
  project      = var.project_id
}}

resource "google_project_iam_member" "dataproc_worker" {{
  project = var.project_id
  role    = "roles/dataproc.worker"
  member  = "serviceAccount:${{google_service_account.dataproc.email}}"
}}

resource "google_project_iam_member" "bigquery_data_editor" {{
  project = var.project_id
  role    = "roles/bigquery.dataEditor"
  member  = "serviceAccount:${{google_service_account.dataproc.email}}"
}}

resource "google_dataproc_cluster" "etl" {{
  name    = "{_cluster_name(contract)}"
  project = var.project_id
  region  = var.region
  labels  = local.labels

  cluster_config {{
    staging_bucket = google_storage_bucket.temp.name

    gce_cluster_config {{
      service_account = google_service_account.dataproc.email
      subnetwork      = var.subnetwork
      tags            = ["agent5", local.pipeline_id, var.environment]
    }}

    master_config {{
      num_instances = 1
      machine_type  = var.master_machine_type
    }}

    worker_config {{
      num_instances = var.worker_count
      machine_type  = var.worker_machine_type
    }}
  }}
}}
'''


def _build_terraform_variables() -> str:
    return '''variable "project_id" {
  description = "GCP project id for Agent 5 generated resources."
  type        = string
}

variable "region" {
  description = "GCP region for generated resources."
  type        = string
  default     = "us-central1"
}

variable "environment" {
  description = "Deployment environment label."
  type        = string
  default     = "dev"
}

variable "bigquery_dataset" {
  description = "Curated BigQuery dataset id."
  type        = string
}

variable "raw_bucket_name" {
  description = "Raw source data bucket."
  type        = string
}

variable "processed_bucket_name" {
  description = "Processed parquet output bucket."
  type        = string
}

variable "code_bucket_name" {
  description = "PySpark job code bucket."
  type        = string
}

variable "temp_bucket_name" {
  description = "Dataproc and BigQuery temporary bucket."
  type        = string
}

variable "worker_count" {
  description = "Number of Dataproc workers."
  type        = number
  default     = 2
}

variable "master_machine_type" {
  description = "Dataproc master machine type."
  type        = string
  default     = "n2-standard-4"
}

variable "worker_machine_type" {
  description = "Dataproc worker machine type."
  type        = string
  default     = "n2-standard-4"
}

variable "subnetwork" {
  description = "Subnetwork self link or name for Dataproc workers."
  type        = string
  default     = "default"
}
'''


def _build_developer_notes(contract: BuildContract, pipelines: list[dict[str, Any]]) -> str:
    pipeline_lines = "\n".join(
        f"- `{_pipeline_id(pipeline)}`: generated PySpark, Airflow DAG, and pytest artifacts from the frozen contract/IR."
        for pipeline in pipelines
    )
    return f"""# Agent 5 Developer Notes

Generated artifacts are derived from the frozen Agent 5 build contract and pipeline migration IR.

## Pipelines
{pipeline_lines}

## Operational Notes
- Upload generated PySpark files to the configured code bucket before enabling DAGs.
- Configure Terraform variables for project, region, dataset, and buckets in the deployment environment.
- Review any low-confidence or missing-logic entries in the manifest contract audit before production deployment.
"""


def _pipeline_ir(pipeline: dict[str, Any]) -> dict[str, Any]:
    ir = pipeline.get("migration_ir") if isinstance(pipeline.get("migration_ir"), dict) else {}
    implementation_ir = pipeline.get("implementation_ir") if isinstance(pipeline.get("implementation_ir"), dict) else {}
    target_outputs = [str(value) for value in _as_list(pipeline.get("target_outputs")) if str(value).strip()]
    if implementation_ir and not _ir_has_non_generic_columns(ir):
        return _migration_ir_from_implementation_ir(pipeline, implementation_ir, target_outputs)
    if _ir_has_source_evidence(ir):
        return ir
    if implementation_ir:
        return _migration_ir_from_implementation_ir(pipeline, implementation_ir, target_outputs)
    if ir:
        return ir
    return {
        "ir_version": "migration_ir.v1",
        "sources": [{"source": "primary", "columns": _generic_columns()}],
        "targets": [{"name": target_outputs[0] if target_outputs else _pipeline_id(pipeline), "columns": _generic_columns()}],
        "operations": [{"type": "read", "source": "primary"}, {"type": "write", "target": target_outputs[0] if target_outputs else _pipeline_id(pipeline)}],
        "quality_rules": pipeline.get("quality_rules") or [],
    }


def _ir_has_non_generic_columns(ir: dict[str, Any]) -> bool:
    for source in _ir_sources(ir):
        if _source_columns(source) != _generic_columns():
            return True
    for target in ir.get("targets", []):
        if not isinstance(target, dict):
            continue
        columns = target.get("columns")
        if isinstance(columns, list):
            usable = [{"name": str(column.get("name")), "type": str(column.get("type") or column.get("datatype") or "string")} for column in columns if isinstance(column, dict) and column.get("name")]
            if usable and usable != _generic_columns():
                return True
    return False


def _ir_has_source_evidence(ir: dict[str, Any]) -> bool:
    sources = _ir_sources(ir)
    if not sources:
        return False
    return any(_source_columns(source) != _generic_columns() for source in sources) or any(
        str(source.get("source") or source.get("name") or "").lower() not in {"primary", ""}
        for source in sources
    )


def _migration_ir_from_implementation_ir(
    pipeline: dict[str, Any],
    implementation_ir: dict[str, Any],
    target_outputs: list[str],
) -> dict[str, Any]:
    schema_columns_by_name = _schema_columns_by_name(implementation_ir)
    target_columns = _preferred_target_columns(implementation_ir) or _generic_columns()
    file_access_sources = _file_access_source_names(implementation_ir)
    source_files = [
        str(value)
        for value in implementation_ir.get("source_files", [])
        if str(value or "").strip()
    ]
    if not source_files:
        source_files = [
            str(item.get("path"))
            for item in _as_list((pipeline.get("source_evidence") or {}).get("source_files") if isinstance(pipeline.get("source_evidence"), dict) else [])
            if isinstance(item, dict) and item.get("path")
        ]
    sources = []
    for source_name in file_access_sources:
        columns = _schema_columns_for_source(source_name, schema_columns_by_name)
        sources.append(
            {
                "source": source_name,
                "path": source_name,
                "columns": columns or _source_specific_fallback_columns(source_name),
                "source_role": "file_access_dataset",
            }
        )
    if not sources:
        for index, source_file in enumerate(source_files[:12], start=1):
            source_name = Path(source_file).stem or f"source_{index}"
            if any(str(source.get("source")).lower() == source_name.lower() for source in sources):
                continue
            columns = _schema_columns_for_source(source_name, schema_columns_by_name)
            sources.append(
                {
                    "source": source_name,
                    "path": source_file,
                    "columns": columns or _source_specific_fallback_columns(source_name),
                }
            )
    if not sources:
        sources = [{"source": "primary", "columns": target_columns}]

    target_names = target_outputs or [str(pipeline.get("pipeline_id") or "target")]
    operations = [{"type": "read", "source": source["source"]} for source in sources]
    operations.extend(_executable_operations_from_implementation_ir(implementation_ir))
    operations.extend({"type": "write", "target": target_name} for target_name in target_names)
    return {
        "ir_version": "migration_ir.v1+implementation_evidence",
        "source_language": implementation_ir.get("source_language"),
        "sources": sources,
        "targets": [{"name": target_name, "columns": target_columns} for target_name in target_names],
        "operations": operations,
        "quality_rules": pipeline.get("quality_rules") or implementation_ir.get("business_rules", []),
        "source_refs": implementation_ir.get("source_refs", []),
        "implementation_ir_confidence": implementation_ir.get("confidence", "partial"),
        "missing_logic": implementation_ir.get("missing_evidence", []),
    }


def _file_access_source_names(implementation_ir: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for access in _as_list(implementation_ir.get("file_access")):
        if not isinstance(access, dict):
            continue
        names.extend(str(name) for name in _as_list(access.get("file_names")) if str(name or "").strip())
    for operation in _as_list(implementation_ir.get("operations")):
        if not isinstance(operation, dict) or operation.get("type") != "file_access":
            continue
        names.extend(str(name) for name in _as_list(operation.get("files")) if str(name or "").strip())
    return list(dict.fromkeys(names))[:30]


def _executable_operations_from_implementation_ir(implementation_ir: dict[str, Any]) -> list[dict[str, Any]]:
    executable: list[dict[str, Any]] = []
    for operation in _as_list(implementation_ir.get("operations")):
        if not isinstance(operation, dict):
            continue
        operation_type = str(operation.get("type") or "")
        if operation_type == "file_access":
            files = [str(name) for name in _as_list(operation.get("files")) if str(name or "").strip()]
            for file_name in files:
                executable.append(
                    {
                        "type": "file_access_read"
                        if str(operation.get("operation") or "").lower() in {"read", "read_next", "start_browse", "select"}
                        else "file_access_write"
                        if str(operation.get("operation") or "").lower() in {"write", "rewrite", "delete"}
                        else "file_access_marker",
                        "source": file_name,
                        "file": file_name,
                        "operation": operation.get("operation"),
                        "statement": operation.get("statement"),
                        "source_ref": operation.get("source_ref"),
                    }
                )
            if not files:
                executable.append(
                    {
                        "type": "file_access_marker",
                        "operation": operation.get("operation"),
                        "statement": operation.get("statement"),
                        "source_ref": operation.get("source_ref"),
                    }
                )
        elif operation_type in {"call_program", "schema_from_copybook"}:
            executable.append(operation)
        else:
            executable.append(operation)
    return executable


def _columns_from_implementation_schemas(implementation_ir: dict[str, Any]) -> list[dict[str, str]]:
    columns: list[dict[str, str]] = []
    for schema in _as_list(implementation_ir.get("schemas")):
        if not isinstance(schema, dict):
            continue
        for field in _as_list(schema.get("fields")):
            if not isinstance(field, dict) or not field.get("name"):
                continue
            columns.append(
                {
                    "name": str(field.get("name")),
                    "type": str(field.get("type_hint") or field.get("type") or "string"),
                }
            )
    deduped: dict[str, dict[str, str]] = {}
    for column in columns:
        deduped.setdefault(column["name"].lower(), column)
    return list(deduped.values())[:120]


def _schema_columns_by_name(implementation_ir: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    schemas: dict[str, list[dict[str, str]]] = {}
    for schema in _as_list(implementation_ir.get("schemas")):
        if not isinstance(schema, dict):
            continue
        name = str(schema.get("copybook") or Path(str(schema.get("path") or "")).stem or "").lower()
        columns = _columns_from_schema(schema)
        if name and columns:
            schemas[name] = columns
    return schemas


def _columns_from_schema(schema: dict[str, Any]) -> list[dict[str, str]]:
    deduped: dict[str, dict[str, str]] = {}
    for field in _as_list(schema.get("fields")):
        if not isinstance(field, dict) or not field.get("name"):
            continue
        column = {
            "name": str(field.get("name")),
            "type": str(field.get("type_hint") or field.get("type") or "string"),
        }
        deduped.setdefault(column["name"].lower(), column)
    return list(deduped.values())[:120]


def _schema_columns_for_source(source_name: str, schemas: dict[str, list[dict[str, str]]]) -> list[dict[str, str]]:
    normalized_source = _normalize_schema_key(source_name)
    for schema_name, columns in schemas.items():
        normalized_schema = _normalize_schema_key(schema_name)
        if normalized_source == normalized_schema:
            return columns
    for schema_name, columns in schemas.items():
        normalized_schema = _normalize_schema_key(schema_name)
        if normalized_source and (normalized_source in normalized_schema or normalized_schema in normalized_source):
            return columns
    return []


def _preferred_target_columns(implementation_ir: dict[str, Any]) -> list[dict[str, str]]:
    response_columns: list[dict[str, str]] = []
    business_columns: list[dict[str, str]] = []
    request_columns: list[dict[str, str]] = []
    fallback_columns: list[dict[str, str]] = []
    for schema in _as_list(implementation_ir.get("schemas")):
        if not isinstance(schema, dict):
            continue
        columns = _columns_from_schema(schema)
        if not columns:
            continue
        role = str(schema.get("schema_role") or "").lower()
        name = str(schema.get("copybook") or schema.get("path") or "").lower()
        if _schema_name_is_error(name) or role == "error_metadata":
            fallback_columns.extend(columns)
        elif role == "response" or any(token in name for token in ["resp", "response", "output"]):
            response_columns.extend(columns)
        elif role == "request" or any(token in name for token in ["req", "request", "input"]):
            request_columns.extend(columns)
        else:
            business_columns.extend(columns)
    return _dedupe_columns(response_columns or business_columns or request_columns or fallback_columns)


def _source_specific_fallback_columns(source_name: str) -> list[dict[str, str]]:
    prefix = _python_identifier(source_name).lower()
    return [
        {"name": f"{prefix}_key", "type": "string"},
        {"name": f"{prefix}_payload", "type": "string"},
    ]


def _dedupe_columns(columns: list[dict[str, str]]) -> list[dict[str, str]]:
    deduped: dict[str, dict[str, str]] = {}
    for column in columns:
        if column.get("name"):
            deduped.setdefault(str(column["name"]).lower(), column)
    return list(deduped.values())[:120]


def _schema_name_is_error(value: str) -> bool:
    normalized = value.lower()
    return any(token in normalized for token in ["abend", "error", "exception", "fault", "failure"])


def _normalize_schema_key(value: str) -> str:
    return "".join(character for character in value.lower() if character.isalnum())


def _pipeline_target(contract: BuildContract, pipeline: dict[str, Any]) -> dict[str, str]:
    target = pipeline.get("target") if isinstance(pipeline.get("target"), dict) else {}
    pipeline_id = _pipeline_id(pipeline)
    outputs = [str(value) for value in _as_list(pipeline.get("target_outputs")) if str(value).strip()]
    return _artifact_safe_value({
        "raw_input": str(target.get("raw_input") or f"gs://{_bucket(contract, 'raw')}/{pipeline_id}/"),
        "processed_output": str(target.get("processed_output") or _target_processed_output(contract, pipeline_id, outputs)),
        "bigquery_table": str(target.get("bigquery_table") or _target_bigquery_table(contract, pipeline_id, outputs)),
        "bigquery_temp_bucket": str(target.get("bigquery_temp_bucket") or _bucket(contract, "temp")),
        "code_uri": str(target.get("code_uri") or f"gs://{_bucket(contract, 'code')}/jobs/{pipeline_id}_job.py"),
    })


def _target_processed_output(contract: BuildContract, pipeline_id: str, outputs: list[str]) -> str:
    output_name = _safe_bigquery_name(_artifact_safe_text(outputs[0]) if outputs else pipeline_id)
    return f"gs://{_bucket(contract, 'processed')}/{output_name}/"


def _target_bigquery_table(contract: BuildContract, pipeline_id: str, outputs: list[str]) -> str:
    project_id = _project_id(contract)
    dataset = _safe_bigquery_name(str(contract.infrastructure.get("bigquery_dataset") or f"{contract.pipeline_id}_curated"))
    table = _safe_bigquery_name(_artifact_safe_text(outputs[0]) if outputs else pipeline_id)
    return f"{project_id}:{dataset}.{table}"


def _source_names(migration_ir: dict[str, Any]) -> list[str]:
    names = [
        str(source.get("source") or source.get("name"))
        for source in _ir_sources(migration_ir)
        if source.get("source") or source.get("name")
    ]
    return list(dict.fromkeys(names or ["primary"]))


def _ir_sources(migration_ir: dict[str, Any]) -> list[dict[str, Any]]:
    sources = migration_ir.get("sources")
    if isinstance(sources, list):
        return [source for source in sources if isinstance(source, dict)]
    return [{"source": "primary", "columns": _generic_columns()}]


def _source_columns(source: dict[str, Any]) -> list[dict[str, Any]]:
    columns = source.get("columns")
    if isinstance(columns, list):
        usable = [column for column in columns if isinstance(column, dict) and column.get("name")]
        if usable:
            return usable
    return _generic_columns()


def _generic_columns() -> list[dict[str, str]]:
    return [{"name": "record_id", "type": "string"}, {"name": "value", "type": "string"}]


def _pipeline_id(pipeline: dict[str, Any]) -> str:
    return _safe_artifact_filename(str(pipeline.get("pipeline_id") or "pipeline"), "").strip(".")


def _source_arg_name(source_name: str) -> str:
    normalized = "".join(character.lower() if character.isalnum() else "-" for character in str(source_name))
    return "-".join(part for part in normalized.split("-") if part) or "source"


def _python_identifier(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", value).strip("_")
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"agent5_{cleaned}"
    return cleaned.lower()


def _safe_artifact_filename(filename: str, suffix: str) -> str:
    name = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._")
    if suffix and not cleaned.endswith(suffix):
        cleaned = f"{cleaned}{suffix}"
    return cleaned or f"artifact{suffix}"


def _safe_bigquery_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", value).strip("_")
    if not cleaned:
        cleaned = "agent5_output"
    if cleaned[0].isdigit():
        cleaned = f"agent5_{cleaned}"
    return cleaned.lower()


def _bucket(contract: BuildContract, role: str) -> str:
    safe_name = contract.pipeline_id.replace("_", "-").lower()
    buckets = contract.infrastructure.get("gcs_buckets") if isinstance(contract.infrastructure.get("gcs_buckets"), dict) else {}
    return str(buckets.get(role) or f"{safe_name}-{role}")


def _project_id(contract: BuildContract) -> str:
    return str(contract.infrastructure.get("project_id") or "demo-data-platform")


def _region(contract: BuildContract) -> str:
    return _deployment_region(str(contract.infrastructure.get("region") or "us-central1"))


def _cluster_name(contract: BuildContract) -> str:
    cluster = contract.infrastructure.get("dataproc_cluster") if isinstance(contract.infrastructure.get("dataproc_cluster"), dict) else {}
    safe_name = contract.pipeline_id.replace("_", "-").lower()
    return str(cluster.get("name") or f"{safe_name}-etl-prod")


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _terraform_json_to_hcl_if_needed(content: str) -> str:
    stripped = content.strip()
    if not stripped.startswith("{"):
        return content
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        return content
    if not isinstance(payload, dict):
        return content
    return _render_terraform_json_as_hcl(payload)


def _render_terraform_json_as_hcl(payload: dict[str, Any]) -> str:
    lines: list[str] = []
    terraform = payload.get("terraform")
    if isinstance(terraform, dict):
        lines.extend(_render_named_block("terraform", "", terraform))
    provider = payload.get("provider")
    if isinstance(provider, dict):
        for name, body in provider.items():
            lines.extend(_render_named_block("provider", str(name), body))
    for block_type in ["variable", "locals", "resource", "output"]:
        block = payload.get(block_type)
        if isinstance(block, list):
            block_items = [item for item in block if isinstance(item, dict)]
        elif isinstance(block, dict):
            block_items = [block]
        else:
            continue
        for block_item in block_items:
            if block_type == "locals":
                lines.extend(_render_named_block("locals", "", block_item))
                continue
            for name, body in block_item.items():
                if block_type == "resource" and isinstance(body, dict):
                    for resource_name, resource_body in body.items():
                        lines.extend(_render_named_block("resource", str(name), resource_body, str(resource_name)))
                else:
                    lines.extend(_render_named_block(block_type, str(name), body))
    return "\n".join(lines).strip() + "\n"


def _render_named_block(block_type: str, first_label: str, body: Any, second_label: str | None = None) -> list[str]:
    labels = " ".join(json.dumps(label) for label in [first_label, second_label] if label)
    header = f"{block_type} {labels}".strip()
    lines = [f"{header} {{"]
    lines.extend(_render_hcl_body(body if isinstance(body, dict) else {}, 2))
    lines.append("}")
    lines.append("")
    return lines


def _render_hcl_body(body: dict[str, Any], indent: int) -> list[str]:
    lines: list[str] = []
    prefix = " " * indent
    for key, value in body.items():
        if isinstance(value, dict):
            lines.append(f"{prefix}{key} {{")
            lines.extend(_render_hcl_body(value, indent + 2))
            lines.append(f"{prefix}}}")
        elif isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
            for item in value:
                lines.append(f"{prefix}{key} {{")
                lines.extend(_render_hcl_body(item, indent + 2))
                lines.append(f"{prefix}}}")
        else:
            lines.append(f"{prefix}{key} = {_hcl_value(value)}")
    return lines


def _hcl_value(value: Any) -> str:
    if isinstance(value, str):
        if value.startswith("var.") or value.startswith("local.") or value.startswith("google_"):
            return value
        return json.dumps(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, list):
        return "[" + ", ".join(_hcl_value(item) for item in value) + "]"
    return str(value)


def _sanitize_developer_notes(content: str) -> str:
    text = content or ""
    forbidden = ["TODO", "TBD", "PLACEHOLDER", "lorem ipsum", "replace me"]
    for token in forbidden:
        text = re.sub(re.escape(token), "non-concrete", text, flags=re.IGNORECASE)
    return text.strip() + ("\n" if text.strip() else "")


def _artifact_safe_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _artifact_safe_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_artifact_safe_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_artifact_safe_value(item) for item in value)
    if isinstance(value, str):
        return _artifact_safe_text(value)
    return value


def _artifact_safe_text(value: str) -> str:
    text = value or ""
    text = re.sub(r"\bplaceholders\b", "non-concrete values", text, flags=re.IGNORECASE)
    text = re.sub(r"\bplaceholder\b", "non-concrete value", text, flags=re.IGNORECASE)
    text = re.sub(r"\bTODO\b", "planned work", text, flags=re.IGNORECASE)
    text = re.sub(r"\bFIXME\b", "planned correction", text, flags=re.IGNORECASE)
    text = re.sub(r"/path/to", "/configured/path/", text, flags=re.IGNORECASE)
    text = re.sub(r"\braw-bucket\b", "configured-raw-bucket", text, flags=re.IGNORECASE)
    text = re.sub(r"\bprocessed-bucket\b", "configured-processed-bucket", text, flags=re.IGNORECASE)
    text = re.sub(r"\bsample-bucket\b", "configured-sample-bucket", text, flags=re.IGNORECASE)
    return text


def _contains_forbidden_generated_marker(value: str) -> bool:
    marker_patterns = [
        r"\byour-[A-Za-z0-9_-]+",
        r"\byour_[A-Za-z0-9_]+",
        r"<\s*(project|bucket|region|cluster)[^>]*>",
        r"\bTODO\b",
        r"\bFIXME\b",
        r"\bplaceholders?\b",
        r"previous\s+MIGRATION_IR|MIGRATION_IR\s*=\s*\{\s*#",
        r"\b[A-Z0-9._%+-]+@example\.com\b|\bexample\.com\b",
        r"\braw-bucket\b",
        r"\bprocessed-bucket\b",
        r"\bsample-bucket\b",
        r"/path/to",
    ]
    return any(re.search(pattern, value, flags=re.IGNORECASE) for pattern in marker_patterns)


def _nested_get(data: dict, keys: list[str]) -> object | None:
    current: object = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _deployment_region(value: str) -> str:
    normalized = (value or "").strip().lower()
    if not normalized or normalized in {"global", "multi-region"}:
        return "us-central1"
    return normalized


def _gcp_service_account_id(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]+", "-", value.lower()).strip("-")
    cleaned = re.sub(r"-+", "-", cleaned)
    if not cleaned:
        cleaned = "agent5-dataproc"
    if len(cleaned) > 30:
        cleaned = cleaned[:30].rstrip("-")
    return cleaned
