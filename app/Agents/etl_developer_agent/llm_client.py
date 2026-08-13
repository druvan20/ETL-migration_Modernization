from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.Agents.etl_developer_agent.models import (
    Agent5InputBundle,
    BuildContract,
    GeneratedArtifactBundle,
    LLMIrPatchProposal,
    PipelineArtifactEnhancement,
    SourceDocument,
    ValidationResult,
)


DEFAULT_AGENT5_MODEL = "gpt-4o"


class Agent5LLMError(RuntimeError):
    """Raised when Agent 5 cannot obtain a valid model-generated artifact bundle."""


class OpenAIArtifactGenerator:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.getenv("AGENT5_OPENAI_MODEL", DEFAULT_AGENT5_MODEL)

    def generate(self, contract: BuildContract) -> GeneratedArtifactBundle:
        prompt = _build_generation_prompt(contract)
        return self._request_bundle(prompt)

    def repair(
        self,
        contract: BuildContract,
        current_bundle: GeneratedArtifactBundle,
        validation_results: list[ValidationResult],
        repair_plan: dict[str, Any] | None = None,
    ) -> GeneratedArtifactBundle:
        prompt = _build_repair_prompt(contract, current_bundle, validation_results, repair_plan or {})
        return self._request_bundle(prompt)

    def _request_bundle(self, prompt: str) -> GeneratedArtifactBundle:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=_openai_timeout_seconds())
            response = client.responses.create(
                model=self.model,
                input=[
                    {
                        "role": "system",
                        "content": (
                            "You are Agent 5, a senior ETL migration developer. "
                            "Return only strict JSON matching the requested schema. "
                            "Generated code must be production-oriented, syntactically valid, "
                            "and must not include markdown fences."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            )
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI artifact generation failed: {exc}") from exc

        output_text = _extract_output_text(response)
        payload = _extract_json_object(output_text)
        try:
            return GeneratedArtifactBundle.model_validate(payload)
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI returned invalid artifact bundle JSON: {exc}") from exc


class OpenAIInputSynthesizer:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.getenv("AGENT5_OPENAI_MODEL", DEFAULT_AGENT5_MODEL)

    def synthesize(self, documents: list[SourceDocument]) -> Agent5InputBundle:
        prompt = f"""Create the Agent 5 input bundle from upstream migration artifacts.

Return exactly one JSON object with these fields:
- pipeline_id: non-empty snake_case id
- pipeline_name
- target_stack: object with runtime, orchestrator, storage, warehouse, iac
- source: object
- target: object
- transformations: non-empty list of transformation rule objects
- quality_rules: list of objects, never strings
- orchestration: object with schedule and retries
- infrastructure: object
- sample_data: list of row objects, never strings
- pipelines: optional list of pipeline objects. Preserve this list when upstream documents define multiple pipelines/jobs.

Use the uploaded documents as source of truth. If a detail is unknown, choose a concrete GCP/PySpark/Airflow/Terraform default and record the assumption in an object field.

For Airflow or Cloud Composer schedules, emit a canonical Airflow schedule only:
- Prefer 5-field cron expressions such as "0 3 * * *".
- Accept Airflow presets such as "@daily" only when no specific time is provided.
- Convert natural language schedules. Example: "03:00 UTC daily" must become "0 3 * * *".
- Do not emit "03:00 UTC daily", "daily at 03:00", or other prose in orchestration.schedule.

Do not emit placeholder-like values anywhere. Forbidden values and patterns include:
your-*, your_*, <project>, <bucket>, <region>, TODO, FIXME, placeholder, example.com,
raw-bucket, processed-bucket, sample-bucket, and /path/to.

When upstream documents do not provide infrastructure values, use deployable defaults like:
- project_id: demo-data-platform
- region: us-central1
- gcs_buckets.raw: derive from the concrete pipeline_id with underscores converted to hyphens, for example customer-orders-migration-raw
- gcs_buckets.processed: derive from the concrete pipeline_id with underscores converted to hyphens, for example customer-orders-migration-processed
- bigquery_dataset: derive from the concrete pipeline_id with suffix "_curated"

Multi-pipeline portfolio rule:
- If the uploaded documents describe multiple pipelines/jobs/DAGs, set pipeline_id to a portfolio-level snake_case id and include every pipeline in a top-level pipelines array.
- Each pipelines[] item must include pipeline_id, pipeline_name, schedule, retries, sources, target, runtime_interface, transformations, quality_rules, and test_cases when available.
- Do not collapse multiple independent pipelines into one pipeline.
- Fixed Agent 2 technical spec rule: when the uploaded technical spec contains pipeline_technical_mapping[].target_jobs[], treat that array as the authoritative job inventory. Emit one pipelines[] item per target_jobs[] item, using job_id as pipeline_id and preserving source_job_name, source_type, target_component, target_outputs, and implementation_note.
- Functional-spec enrichment rule: when business_capabilities[].source_outputs overlaps a target job's target_outputs, attach the capability name and acceptance_criteria to that pipeline item.

GCS bucket rules:
- Bucket names must be lowercase DNS-compatible names.
- Use letters, numbers, hyphens, and dots only.
- Never use underscores in GCS bucket names.

Uploaded documents:
{json.dumps([document.model_dump() for document in documents], indent=2, sort_keys=True)}
"""
        payload = self._request_json(prompt)
        try:
            bundle = Agent5InputBundle.model_validate(payload)
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI returned invalid Agent 5 input bundle JSON: {exc}") from exc
        bundle.upstream_documents = documents
        return bundle

    def _request_json(self, prompt: str) -> dict[str, Any]:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=_openai_timeout_seconds())
            response = client.responses.create(
                model=self.model,
                input=[
                    {
                        "role": "system",
                        "content": (
                            "You are Agent 5 input synthesizer. Return only strict JSON. "
                            "Do not include markdown fences. Produce concrete deployment values; "
                            "never emit placeholder-like strings."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            )
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI input synthesis failed: {exc}") from exc
        return _extract_json_object(_extract_output_text(response))


class OpenAIIrPatchPlanner:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.getenv("AGENT5_OPENAI_MODEL", DEFAULT_AGENT5_MODEL)

    def propose_patch(
        self,
        contract: BuildContract,
        failure: ValidationResult,
        pipeline: dict[str, Any],
    ) -> LLMIrPatchProposal:
        prompt = _build_ir_patch_prompt(contract, failure, pipeline)
        try:
            from openai import OpenAI

            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=_openai_timeout_seconds())
            response = client.responses.create(
                model=self.model,
                input=[
                    {
                        "role": "system",
                        "content": (
                            "You are Agent 5's bounded IR patch planner. Return only strict JSON. "
                            "Patch only the migration_ir slice needed to resolve the supplied validation failure. "
                            "Prefer source-evidenced mappings. Do not invent business logic beyond the provided contract."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            )
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI IR patch planning failed: {exc}") from exc
        try:
            return LLMIrPatchProposal.model_validate(_extract_json_object(_extract_output_text(response)))
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI returned invalid IR patch proposal JSON: {exc}") from exc


class OpenAIArtifactCoverageAuditor:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.getenv("AGENT5_OPENAI_MODEL", DEFAULT_AGENT5_MODEL)

    def audit(self, contract: BuildContract, artifact_contents: dict[str, str]) -> list[ValidationResult]:
        prompt = _build_artifact_coverage_prompt(contract, artifact_contents)
        try:
            from openai import OpenAI

            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=_openai_timeout_seconds())
            response = client.responses.create(
                model=self.model,
                input=[
                    {
                        "role": "system",
                        "content": (
                            "You are Agent 5's semantic coverage auditor. Return only strict JSON. "
                            "Compare generated artifacts to the supplied upstream inputs and frozen build contract. "
                            "Do not require domain rules unless they are explicitly present in the inputs or contract."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            )
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI artifact coverage audit failed: {exc}") from exc
        payload = _extract_json_object(_extract_output_text(response))
        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list):
            raise Agent5LLMError("OpenAI artifact coverage audit returned no results list")
        try:
            return [ValidationResult.model_validate(result) for result in results if isinstance(result, dict)]
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI returned invalid coverage validation JSON: {exc}") from exc


class OpenAIPipelineArtifactEnhancer:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.getenv("AGENT5_OPENAI_MODEL", DEFAULT_AGENT5_MODEL)

    def enhance(
        self,
        contract: BuildContract,
        pipeline: dict[str, Any],
        pyspark_job: str,
        airflow_dag: str,
        pytest_tests: str,
        round_number: int,
    ) -> PipelineArtifactEnhancement:
        prompt = _build_pipeline_enhancement_prompt(
            contract,
            pipeline,
            pyspark_job,
            airflow_dag,
            pytest_tests,
            round_number,
        )
        try:
            from openai import OpenAI

            client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=_openai_timeout_seconds())
            response = client.responses.create(
                model=self.model,
                input=[
                    {
                        "role": "system",
                        "content": (
                            "You are Agent 5's per-pipeline source-evidence code generator. "
                            "Return only strict JSON. Regenerate only the supplied pipeline files from source evidence. "
                            "Preserve the required runtime interface and do not rewrite unrelated pipelines."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            )
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI pipeline artifact enhancement failed: {exc}") from exc
        try:
            return PipelineArtifactEnhancement.model_validate(_extract_json_object(_extract_output_text(response)))
        except Exception as exc:
            raise Agent5LLMError(f"OpenAI returned invalid pipeline enhancement JSON: {exc}") from exc


def should_use_openai() -> bool:
    setting = os.getenv("AGENT5_LLM_ENABLED", "auto").lower()
    if setting in {"1", "true", "yes"}:
        return True
    if setting in {"0", "false", "no"}:
        return False
    return bool(os.getenv("OPENAI_API_KEY"))


def _openai_timeout_seconds() -> float:
    raw_value = os.getenv("AGENT5_OPENAI_TIMEOUT_SECONDS", "120")
    try:
        return max(5.0, float(raw_value))
    except ValueError:
        return 120.0


def _build_generation_prompt(contract: BuildContract) -> str:
    return f"""Generate a complete ETL Developer Agent artifact bundle.

Return exactly one strict JSON object with string keys:
- pyspark_job
- airflow_dag
- terraform_main
- terraform_variables
- pytest_tests
- developer_notes

For multi-pipeline contracts, also return object keys:
- pyspark_jobs: filename to Python source
- airflow_dags: filename to DAG Python source
- pytest_files: filename to pytest source

Hard requirements:
- build_contract.pipelines is authoritative.
- Generate exactly one PySpark job, one Airflow DAG, and one pytest file for every pipeline_id.
- Filenames must be exactly {{pipeline_id}}_job.py, {{pipeline_id}}_dag.py, and test_{{pipeline_id}}_transformations.py.
- Do not emit artifact entries beyond build_contract.pipelines.
- Generate from migration_ir, target_outputs, acceptance_criteria, transformations, quality_rules, migration_actions, and upstream_documents.
- Treat scaffold completeness and Python compilation as insufficient for production readiness.
- Preserve source-system behavior when source_evidence or implementation_ir is present; do not merely annotate source operations as metadata.
- Do not introduce source-system, domain, column, or business-rule assumptions that are absent from the build contract or upstream documents.
- If schema, field mappings, or business rules are missing, mark the gap clearly in developer_notes and do not claim semantic completeness.

PySpark requirements:
- Define build_spark(), apply_transformations(...), apply_quality_rules(...), parse_args(...), and main().
- Use explicit StructType schemas for every source in migration_ir.sources.
- Read each source with spark.read.schema(...).
- Implement only operations present in migration_ir or directly evidenced by upstream documents.
- Write processed parquet output and curated BigQuery output using the BigQuery connector format.
- Use argparse consistently, and ensure the DAG passes the same arguments.
- Include logging, runtime argument validation, and BigQuery temporaryGcsBucket configuration.
- The PySpark source must literally contain: def build_spark, def apply_transformations, def apply_quality_rules, def parse_args, def main, format("bigquery"), temporaryGcsBucket, StructType, StructField, logging, argparse, and except Exception.
- The PySpark main path must call apply_quality_rules(apply_transformations(...)) before writing outputs.

DAG requirements:
- Valid Airflow Python using DataprocSubmitJobOperator.
- main_python_file_uri must be a cluster-readable gs:// URI or a variable-backed URI.
- Use the exact schedule string {contract.schedule!r} and retry count {contract.retries}.
- Use concrete project, bucket, table, and code URI values from the matching pipeline target when supplied.
- The DAG source must literally contain: DAG(, DataprocSubmitJobOperator, main_python_file_uri, --processed-output, and --bigquery-table.

Terraform requirements:
- Native HCL for .tf files.
- Include provider pinning, variables, raw/processed/code/temp buckets, BigQuery dataset, Dataproc cluster, service account, IAM bindings, labels, and lifecycle rules.
- Preserve configured bucket names and keep bucket names DNS-compatible.

Pytest requirements:
- Import generated jobs from ../pyspark using Path(__file__).resolve().
- Use pytest fixtures for SparkSession.
- Build fixtures from migration_ir source schemas.
- Assert exact rows or exact field values for the pipeline's own target outputs, quality rules, and operation results.
- Do not self-derive expected rows from actual result_dicts.
- Do not use count() >= 0, column-existence-only assertions, or smoke tests as business-rule coverage.
- Do not call test functions at import time.
- The pytest source must literally contain: importlib.import_module, SparkSession, apply_transformations, apply_quality_rules, and either result_dicts, expected_rows, asDict(), len(rows), or row.asDict.

Forbidden values and patterns:
- your-*, your_*
- <project>, <bucket>, <region>, <cluster>
- TODO, FIXME, placeholder
- example.com
- raw-bucket, processed-bucket, sample-bucket
- /path/to

Defaulting rules:
- project_id: demo-data-platform
- region: us-central1
- raw bucket: derive from pipeline_id plus "-raw"
- processed bucket: derive from pipeline_id plus "-processed"
- BigQuery dataset: derive from pipeline_id plus "_curated"

Build contract JSON:
{json.dumps(contract.model_dump(), indent=2, sort_keys=True)}
"""


def _build_artifact_coverage_prompt(contract: BuildContract, artifact_contents: dict[str, str]) -> str:
    compact_documents = [
        {
            "filename": document.filename,
            "document_type": document.document_type,
            "content": document.content[:6000],
        }
        for document in contract.upstream_documents[:8]
    ]
    compact_artifacts = {
        filename: content[:8000]
        for filename, content in sorted(artifact_contents.items())
    }
    return f"""Audit Agent 5 generated artifacts for semantic coverage against the frozen contract and upstream inputs.

Return exactly one JSON object:
{{
  "results": [
    {{
      "check_name": "llm_input_artifact_coverage",
      "status": "PASS|FAIL",
      "message": "specific finding",
      "path": "artifact path or null",
      "severity": "WARNING|BLOCKING",
      "pipeline_id": "pipeline id or null",
      "metadata": {{"missing_requirements": [], "covered_requirements": []}}
    }}
  ]
}}

Audit rules:
- Verify every pipeline in build_contract.pipelines has corresponding PySpark, DAG, and pytest artifacts.
- Verify generated PySpark code covers migration_ir sources, operations, targets, and quality rules.
- Verify pytest artifacts assert the same operation and quality-rule behavior rather than only smoke testing.
- Mark FAIL when generated code uses generic record_id/value schemas despite source schemas/copybooks/table definitions.
- Mark FAIL when source/file/workflow operations are only captured as metadata but not implemented as executable transformations.
- Mark FAIL when pytest expected outputs are derived from the actual result, or when tests only assert counts/columns/importability.
- Verify DAG arguments match the generated PySpark runtime interface.
- Do not require any domain rule, column, source technology, or business process unless it appears in the upstream inputs or build contract.
- Mark FAIL only for concrete missing coverage. Use PASS for covered or not-applicable items, but never pass scaffold-only semantic coverage.

Build contract:
{json.dumps(contract.model_dump(), indent=2, sort_keys=True)[:12000]}

Upstream documents:
{json.dumps(compact_documents, indent=2, sort_keys=True)}

Generated artifacts:
{json.dumps(compact_artifacts, indent=2, sort_keys=True)}
"""


def _build_pipeline_enhancement_prompt(
    contract: BuildContract,
    pipeline: dict[str, Any],
    pyspark_job: str,
    airflow_dag: str,
    pytest_tests: str,
    round_number: int,
) -> str:
    pipeline_id = str(pipeline.get("pipeline_id") or "")
    source_job_name = str(pipeline.get("source_job_name") or pipeline_id)
    compact_documents = _pipeline_relevant_documents(contract, pipeline)
    return f"""Regenerate one Agent 5 pipeline implementation using the supplied source evidence.

Return exactly one JSON object:
{{
  "pipeline_id": {pipeline_id!r},
  "pyspark_job": "complete Python source for this pipeline only",
  "airflow_dag": "complete Airflow DAG Python source for this pipeline only",
  "pytest_tests": "complete pytest source for this pipeline only",
  "semantic_coverage_notes": {{
    "added_behaviors": [],
    "remaining_gaps": [],
    "evidence_used": [],
    "assumptions": []
  }},
  "confidence": 0.0
}}

Enhancement/codegen round: {round_number}

Goal:
- Treat pipeline.implementation_ir and pipeline.source_evidence as the primary source of truth when present.
- Treat the current files as a deployable baseline only, not as semantic truth.
- Move beyond scaffold/pass-through code and remove generic dummy record_id/value behavior when source fields are available.
- Implement source-equivalent behavior evidenced by the pipeline IR; do not only store operations in MIGRATION_IR or comments.
- Preserve every concrete behavior, schema, file operation, copybook/layout rule, call/dependency, validation rule, and business rule that is explicitly evidenced for this pipeline.
- If implementation_ir.source_refs identifies source files, mention those refs in semantic_coverage_notes.evidence_used and implement the equivalent behavior where possible.
- If evidence is missing, keep the interface deployable, record the remaining gap in semantic_coverage_notes.remaining_gaps, and keep confidence below production-MVP level.

Hard boundaries:
- Enhance only pipeline_id {pipeline_id!r}, source job {source_job_name!r}.
- Do not add source-system assumptions unless they appear in the pipeline contract or upstream documents below.
- Do not edit Terraform.
- Do not return markdown fences.
- Do not use placeholder-like text: your-*, your_*, <project>, <bucket>, TODO, FIXME, placeholder, example.com, /path/to.

Non-negotiable PySpark interface:
- Keep top-level functions: build_spark, apply_transformations, apply_quality_rules, parse_args, main.
- Keep processed parquet output and BigQuery output writes.
- Keep BigQuery temporaryGcsBucket support.
- Keep named source CLI args compatible with the DAG.
- Import sys if using sys.argv.
- Do not emit placeholder IR, partial pseudo-code, comments like "previous MIGRATION_IR", or ellipsis objects.
- Prefer explicit StructType schemas based on upstream schemas/copybooks/layouts when present.
- Use source/file names and field names from implementation_ir/source_evidence instead of primary/record_id/value when evidence supplies better names.
- main must call apply_quality_rules(apply_transformations(...)).
- Preserve valid Python syntax and import all Spark helpers you use.
- The PySpark source must literally contain: def build_spark, def apply_transformations, def apply_quality_rules, def parse_args, def main, format("bigquery"), temporaryGcsBucket, StructType, StructField, logging, argparse, and except Exception.
- Read sources with spark.read.schema(...) or another explicit .schema(...) chain.

Non-negotiable DAG interface:
- Keep DataprocSubmitJobOperator.
- main_python_file_uri must remain deployable through gs:// or variable-backed URI.
- DAG args must match parse_args in the PySpark file.
- Preserve schedule and retries from the pipeline/contract.
- The DAG source must literally contain: DAG(, DataprocSubmitJobOperator, main_python_file_uri, --processed-output, and --bigquery-table.

Non-negotiable pytest interface:
- Import this generated job from ../pyspark using Path(__file__).resolve().
- Use SparkSession fixture.
- Test concrete behavior from evidence, not only dummy record_id/value smoke tests.
- Assert exact rows, exact field values, exact row counts, or exact error/quarantine behavior.
- Do not assign expected values from the actual output, such as expected_rows = len(result_dicts).
- Do not use count() >= 0 or column-existence-only assertions as semantic coverage.
- Use field names from source_evidence/copybook/schema catalogs when available.
- The pytest source must literally contain: importlib.import_module, SparkSession, apply_transformations, apply_quality_rules, and exact row/value assertions using result_dicts, expected_rows, asDict(), len(rows), or row.asDict.

Pipeline contract:
{json.dumps(pipeline, indent=2, sort_keys=True, default=str)[:14000]}

Portfolio contract summary:
{json.dumps({
    "run_id": contract.run_id,
    "portfolio_pipeline_id": contract.pipeline_id,
    "pipeline_name": contract.pipeline_name,
    "schedule": contract.schedule,
    "retries": contract.retries,
    "target_stack": contract.target_stack.model_dump(),
    "infrastructure": contract.infrastructure,
}, indent=2, sort_keys=True, default=str)}

Relevant upstream evidence:
{json.dumps(compact_documents, indent=2, sort_keys=True, default=str)}

Current PySpark job:
{pyspark_job[:18000]}

Current Airflow DAG:
{airflow_dag[:9000]}

Current pytest:
{pytest_tests[:12000]}
"""


def _pipeline_relevant_documents(contract: BuildContract, pipeline: dict[str, Any]) -> list[dict[str, str]]:
    needles = {
        str(pipeline.get("pipeline_id") or "").lower(),
        str(pipeline.get("source_job_name") or "").lower(),
        str(pipeline.get("target_component") or "").lower(),
    }
    needles.update(str(value).lower() for value in _as_list(pipeline.get("target_outputs")))
    needles = {needle for needle in needles if needle}
    selected: list[dict[str, str]] = []
    fallback: list[dict[str, str]] = []
    for document in contract.upstream_documents:
        content = document.content
        entry = {
            "filename": document.filename,
            "document_type": document.document_type,
            "content": content[:8000],
        }
        fallback.append(entry)
        lower_content = content.lower()
        if any(needle in lower_content for needle in needles):
            selected.append(entry)
    return (selected or fallback)[:6]


def _build_ir_patch_prompt(contract: BuildContract, failure: ValidationResult, pipeline: dict[str, Any]) -> str:
    return f"""Resolve one Agent 5 migration IR validation failure.

Return exactly one JSON object with this schema:
{{
  "selected_remediation_id": "string",
  "ir_patch": [
    {{"op": "add|replace|remove", "path": "/pipelines/<pipeline_id>/migration_ir/...", "value": "any JSON value"}}
  ],
  "confidence": 0.0,
  "reasoning": "brief explanation, max 500 chars",
  "assumptions": ["short assumption strings"]
}}

Rules:
- Patch only pipeline_id {failure.pipeline_id!r}.
- Use JSON Patch-style paths compatible with the current BuildContract shape.
- Do not generate code. Only patch migration_ir fields.
- Prefer exact source columns from available_symbols and migration_ir.sources[*].columns.
- For TARGET_SCHEMA_MISMATCH, either map the target column to an existing source/produced column by adding source and mapping_type on the target column, or add aggregate any_value/group_by semantics only when the target grain requires it.
- For AMBIGUOUS_SOURCE, add source to the operation only when one source clearly contains the required columns.
- For JOIN_KEY_MISSING, replace only the missing join key with a source-evidenced key.
- For BRANCH_COVERAGE, add only a safe otherwise branch when the target is clear.
- If the failure cannot be fixed safely from evidence, return an empty ir_patch and confidence below 0.6.
- Never remove a pipeline.

Current failure:
{json.dumps(failure.model_dump(), indent=2, sort_keys=True)}

Pipeline contract:
{json.dumps(pipeline, indent=2, sort_keys=True, default=str)}

Portfolio context:
{json.dumps({
    "run_id": contract.run_id,
    "pipeline_id": contract.pipeline_id,
    "pipeline_name": contract.pipeline_name,
    "transformations": contract.transformations,
    "quality_rules": contract.quality_rules,
}, indent=2, sort_keys=True, default=str)}
"""


def _build_repair_prompt(
    contract: BuildContract,
    current_bundle: GeneratedArtifactBundle,
    validation_results: list[ValidationResult],
    repair_plan: dict[str, Any],
) -> str:
    failures = [result.model_dump() for result in validation_results if result.status == "FAIL"]
    failed_checks = {result.check_name for result in validation_results if result.status == "FAIL"}
    targeted_instructions = _repair_instructions_for_failed_checks(failed_checks)
    path_targeted_instructions = _path_targeted_repair_instructions(validation_results)
    return f"""Repair the Agent 5 artifact bundle so every validation failure is resolved.

Return exactly one JSON object with the same keys:
- pyspark_job
- airflow_dag
- terraform_main
- terraform_variables
- pytest_tests
- developer_notes
- pyspark_jobs
- airflow_dags
- pytest_files

Keep the successful parts of the current bundle, but replace any non-deployable values.
Use the repair plan to identify the smallest safe change. Preserve all artifact keys, but change only
the target artifact contents unless a dependent interface also must change.
Do not emit placeholder-like values anywhere, including developer_notes.
Forbidden values and patterns: your-*, your_*, <project>, <bucket>, <region>, <cluster>,
TODO, FIXME, placeholder, example.com, raw-bucket, processed-bucket, sample-bucket, /path/to.

Generated tests must import from ../pyspark, must import col if they call col(...), and must not
execute test_* functions at module import time.
Generated tests must resolve paths relative to Path(__file__).resolve().
Airflow DAGs must submit the PySpark job from a deployable location, not a bare local filename.
For DataprocSubmitJobOperator, main_python_file_uri must be gs://... or a clearly variable-backed URI, not /opt/airflow/jobs. Prefer passing a job dictionary with pyspark_job.main_python_file_uri instead of direct nonstandard operator kwargs.
GCS bucket names must not contain underscores.
PySpark must include explicit schemas, logging/error handling, runtime validation, and BigQuery temporaryGcsBucket.
Explicit schemas are mandatory: import StructType, StructField, and needed Spark SQL data types; define named *_SCHEMA constants for each input source; and read every input with spark.read.schema(SCHEMA).parquet(...), never bare spark.read.parquet(...).
PySpark helper calls must match imports. If code calls when(...), lit(...), col(...), to_date(...), coalesce(...), or row_number(...) directly, import each helper from pyspark.sql.functions; otherwise use F.<helper> with functions imported as F.
PySpark must not call fillna(lit(...)) or fillna(F.lit(...)); use coalesce(..., lit(...)) or scalar/dict fillna.
PySpark repair must preserve each pipeline's own migration_ir operations, target outputs, quality rules, acceptance criteria, and upstream evidence. Do not add unrelated domain examples.
PySpark code must remain syntactically valid. Wrap multi-line chained DataFrame operations in parentheses; never leave a line beginning with `.agg`, `.filter`, `.withColumn`, `.option`, or `.save` outside parentheses.
For python_syntax failures, repair the exact file with the syntax error first before changing semantics. Common fix: `(df.groupBy(...).agg(...))`, not `df.groupBy(...)\n    .agg(...)`.
Generated pytest must cover the exact business rules and edge cases present in migration_ir, quality_rules, acceptance_criteria, and upstream evidence.
Generated pytest must assert exact output rows, exact field values, or exact row dictionaries, not only counts.
Generated pytest fixtures must be Spark type-compatible: use datetime(...) for TimestampType, date(...) for DateType, and Decimal(...) for DecimalType instead of ISO strings/floats.
Terraform must include provider/version pins, Dataproc service account/IAM, labels, subnetwork config, and storage lifecycle policy.
Terraform must be native HCL syntax for .tf files, not a JSON object with "terraform", "provider", "variable", or "resource" keys.
Terraform google_dataproc_cluster must nest master_config and worker_config inside cluster_config, and service_account/subnetwork inside cluster_config.gce_cluster_config.
Terraform Dataproc IAM must include roles/dataproc.worker or an equivalent worker execution role for the generated service account; do not use only roles/dataproc.editor.

Non-negotiable Agent 5 PySpark interface:
- For multi-pipeline contracts, preserve one file per pipeline in pyspark_jobs, airflow_dags, and pytest_files.
- Multi-pipeline repair must not collapse files back into the single pyspark_job/airflow_dag/pytest_tests fields.
- Multi-pipeline repair must not introduce extra file keys that are not exactly derived from build_contract.pipelines.
- build_contract.pipelines is authoritative for file count and filenames during repair.
- The returned pyspark_job string must contain all four top-level functions exactly named:
  def build_spark
  def apply_transformations
  def apply_quality_rules
  def main
- Do not remove or rename any of these functions while repairing.
- apply_transformations must perform the pipeline's own migration_ir transformations and enrichment.
- apply_quality_rules must be a separate function that enforces the pipeline's own quality_rules.
- main must call apply_quality_rules(apply_transformations(...)) before writing outputs.

Non-negotiable generated pytest shape:
- Tests must import both apply_transformations and apply_quality_rules from ../pyspark.
- Tests must define a valid @pytest.fixture for spark or spark_session before using it as an argument to another fixture.
- Tests must use the pipeline's own migration_ir sources, target_outputs, quality_rules, and acceptance_criteria.
- Tests must assert exact row dictionaries, exact field values with exact row counts, or a set/list of exact row dictionaries for the pipeline's target columns.
- Do not rely only on subtract(expected_df), counts, result_df.schema, or positional tuples to prove business rules.

Schedule repair rule:
- The canonical build contract schedule is {contract.schedule!r}.
- If the Airflow DAG has schedule_interval="3 0 * * *" for a 03:00 UTC requirement, repair it to "0 3 * * *".
- Never swap minute and hour fields.

Targeted repair instructions for the current failed checks:
{targeted_instructions}

Path-specific repair checklist:
{path_targeted_instructions}

Repair plan:
{json.dumps(repair_plan, indent=2, sort_keys=True)}

Validation failures:
{json.dumps(failures, indent=2, sort_keys=True)}

Build contract JSON:
{json.dumps(contract.model_dump(), indent=2, sort_keys=True)}

Current artifact bundle JSON:
{json.dumps(current_bundle.model_dump(), indent=2, sort_keys=True)}
"""


def _path_targeted_repair_instructions(validation_results: list[ValidationResult]) -> str:
    failed_results = [result for result in validation_results if result.status == "FAIL" and result.path]
    if not failed_results:
        return "- No path-specific failures were reported."
    instructions: list[str] = []
    for result in failed_results:
        path = result.path or ""
        lower_path = path.lower()
        if "/tests/" in lower_path or "\\tests\\" in lower_path:
            instructions.append(_pytest_file_repair_instruction(path, result.message))
        elif "/terraform/" in lower_path or "\\terraform\\" in lower_path:
            instructions.append(f"- {Path(path).name}: {result.message}")
        elif "/pyspark/" in lower_path or "\\pyspark\\" in lower_path:
            instructions.append(f"- {Path(path).name}: {result.message}")
        elif "/dags/" in lower_path or "\\dags\\" in lower_path:
            instructions.append(f"- {Path(path).name}: {result.message}")
    return "\n".join(dict.fromkeys(instructions)) or "- No path-specific failures were reported."


def _pytest_file_repair_instruction(path: str, message: str) -> str:
    filename = Path(path).name
    return (
        f"- {filename}: {message} Build fixtures from the matching pipeline migration_ir source schemas, "
        "call apply_quality_rules(apply_transformations(...)), and assert exact target rows or exact target field values."
    )


def _repair_instructions_for_failed_checks(failed_checks: set[str]) -> str:
    instructions: list[str] = []
    if "pyspark_required_functions" in failed_checks:
        instructions.append(
            "- pyspark_required_functions: add any missing top-level functions without renaming existing ones. "
            "If apply_quality_rules is missing, create def apply_quality_rules(df): and keep it separate from apply_transformations."
        )
    if "pyspark_quality_rules" in failed_checks:
        instructions.append(
            "- pyspark_quality_rules: ensure apply_quality_rules enforces the quality_rules from the matching pipeline "
            "and returns the filtered DataFrame. For order_id_not_null, ensure apply_quality_rules filters F.col('order_id').isNotNull()."
        )
    if "pyspark_runtime_hardening" in failed_checks:
        instructions.append(
            "- pyspark_runtime_hardening: every generated PySpark job must import StructType, StructField, and the "
            "needed Spark SQL data types; define explicit *_SCHEMA constants for every input source; read inputs with "
            "spark.read.schema(SCHEMA).parquet(...), never bare spark.read.parquet(...); keep argparse required=True "
            "runtime arguments, logging.exception or LOGGER.exception inside except Exception, and BigQuery "
            ".option('temporaryGcsBucket', args.bigquery_temp_bucket)."
        )
    if "pyspark_inventory_quality_rules" in failed_checks:
        instructions.append(
            "- pyspark_pipeline_quality_rules: make apply_quality_rules enforce the null, range, duplicate, or "
            "valid-value checks explicitly present in the pipeline contract."
        )
    if "generated_artifacts_no_placeholders" in failed_checks:
        instructions.append(
            "- generated_artifacts_no_placeholders: remove forbidden marker words from every generated artifact, "
            "including developer_notes. Do not write sentences containing the word placeholder; say concrete values "
            "or non-concrete values instead."
        )
    if "tests_cover_business_rules" in failed_checks:
        instructions.append(
            "- tests_cover_business_rules: add pipeline-specific tests derived from migration_ir, target_outputs, "
            "acceptance_criteria, and quality_rules. Assert exact outputs rather than smoke-test counts."
        )
    if "tests_execute_quality_rules" in failed_checks:
        instructions.append(
            "- tests_execute_quality_rules: call apply_quality_rules(apply_transformations(...)) before asserting "
            "quality-rule behavior and final exact output rows."
        )
    if "tests_cover_production_edge_cases" in failed_checks:
        instructions.append(
            "- tests_cover_production_edge_cases: include edge fixtures for the pipeline's own null, duplicate, "
            "invalid-value, range, join-miss, router, aggregation, or ranking behavior when those rules are present. "
            "Assert exact expected row dictionaries after apply_quality_rules(apply_transformations(...)), not only counts. Include a duplicate order_id with later order_ts when the pipeline has order_id/order_ts semantics."
        )
    if "dag_gcs_bucket_names_valid" in failed_checks:
        instructions.append(
            "- dag_gcs_bucket_names_valid: replace underscores in every literal GCS bucket name with hyphens. "
            "The bucket segment after gs:// and before the next slash must use lowercase letters, numbers, hyphens, "
            "or dots only. For example use gs://retail-ops-code/jobs/app.py, not gs://retail_ops_code/jobs/app.py."
        )
    if "tests_use_spark_compatible_typed_fixtures" in failed_checks:
        instructions.append(
            "- tests_use_spark_compatible_typed_fixtures: use datetime(...) values for TimestampType, "
            "date(...) values for DateType, and Decimal(...) values for DecimalType."
        )
    if "tests_define_spark_session_fixture" in failed_checks:
        instructions.append(
            "- tests_define_spark_session_fixture: decorate def spark_session() or def spark() with @pytest.fixture "
            "before any fixture requests it as an argument."
        )
    if "pyspark_no_column_fillna" in failed_checks:
        instructions.append(
            "- pyspark_no_column_fillna: replace fillna(lit(...)) or fillna(F.lit(...)) with "
            "F.coalesce(F.col(<column>), F.lit(<default>)) for expression-level defaults."
        )
    if "terraform_native_hcl" in failed_checks:
        instructions.append(
            "- terraform_native_hcl: rewrite main.tf and variables.tf as native HCL blocks, not JSON Terraform. "
            "Use terraform { ... }, provider \"google\" { ... }, variable \"project_id\" { ... }, "
            "resource \"google_storage_bucket\" \"raw\" { ... }, and resource \"google_dataproc_cluster\" \"...\" { ... }."
        )
    if "python_syntax" in failed_checks:
        instructions.append(
            "- python_syntax: fix invalid Python before semantic edits. Wrap multi-line Spark chains in parentheses, "
            "for example aggregated_df = (df.groupBy(...).agg(...)); never leave a line starting with .agg/.filter/.option outside parentheses."
        )
    if "dag_uses_configured_data_targets" in failed_checks:
        instructions.append(
            "- dag_uses_configured_data_targets: for each DAG use that pipeline's raw bucket paths, processed output, "
            "BigQuery table, project_id, and gs:// code URI from the build contract pipelines[] target/runtime data."
        )
    if "dag_schedule_and_retries" in failed_checks:
        instructions.append(
            "- dag_schedule_and_retries: each DAG must use the matching pipeline schedule/retries, not a portfolio-wide default."
        )
    if "terraform_labels_networking_lifecycle" in failed_checks:
        instructions.append(
            "- terraform_labels_networking_lifecycle: add labels to buckets/datasets/Dataproc/service account where supported, "
            "lifecycle_rule to storage buckets, and subnetwork/service_account under Dataproc gce_cluster_config."
        )
    if "terraform_dataproc_cluster_valid_shape" in failed_checks:
        instructions.append(
            "- terraform_dataproc_cluster_valid_shape: rewrite google_dataproc_cluster so master_config and "
            "worker_config are inside cluster_config, and service_account/subnetwork are inside "
            "cluster_config.gce_cluster_config."
        )
    if "terraform_has_bigquery_dataset" in failed_checks:
        instructions.append(
            "- terraform_has_bigquery_dataset: include google_bigquery_dataset resources for every dataset referenced by pipeline targets, "
            "for example retail_sales_curated, retail_inventory_curated, and retail_finance_curated."
        )
    return "\n".join(instructions) if instructions else "- No check-specific instructions beyond the hard requirements."


def _extract_output_text(response: Any) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    chunks: list[str] = []
    for item in getattr(response, "output", []) or []:
        for content in getattr(item, "content", []) or []:
            text = getattr(content, "text", None)
            if isinstance(text, str):
                chunks.append(text)
    if chunks:
        return "\n".join(chunks)
    raise Agent5LLMError("OpenAI response did not contain output text")


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.startswith("json"):
            stripped = stripped[4:].strip()
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError as direct_error:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise Agent5LLMError("OpenAI output did not contain a JSON object")
        try:
            payload = json.loads(stripped[start : end + 1])
        except json.JSONDecodeError as recovered_error:
            raise Agent5LLMError(
                "OpenAI output contained malformed JSON and could not be parsed"
            ) from recovered_error
        except Exception as recovered_error:
            raise Agent5LLMError(
                "OpenAI output JSON extraction failed"
            ) from recovered_error
    if not isinstance(payload, dict):
        raise Agent5LLMError("OpenAI output JSON must be an object")
    return payload
