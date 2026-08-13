from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from pydantic import ValidationError

from app.Agents.etl_developer_agent.generators import build_template_bundle, generate_all_artifacts
from app.Agents.etl_developer_agent.graph import (
    Agent5InputError as LangGraphAgent5InputError,
    run_agent5_graph,
    run_agent5_repair_graph,
)
from app.Agents.etl_developer_agent.llm_client import (
    DEFAULT_AGENT5_MODEL,
    Agent5LLMError,
    OpenAIArtifactGenerator,
    OpenAIInputSynthesizer,
    should_use_openai,
)
from app.Agents.etl_developer_agent.models import (
    Agent5InputBundle,
    Agent5RunResult,
    Agent5State,
    Agent5Status,
    ArtifactRef,
    BuildContract,
    GeneratedArtifactBundle,
    LLMConfig,
    RunPaths,
    SourceDocument,
    UploadedMockFile,
    ValidationResult,
)
from app.Agents.etl_developer_agent.validator import (
    gate_blocking_failures,
    quality_gate,
    validate_generated_artifacts,
    validate_manifest_refs,
)
from app.observability import agent_span, set_span_attributes

PROMPT_VERSION = "agent5_artifact_generation_v3"
QUALITY_GATE_POLICY_VERSION = "agent5_quality_gate_v3"


Agent5InputError = LangGraphAgent5InputError


class Agent5Runner:
    def __init__(
        self,
        output_root: Path | str = "agent5_runs",
        status_callback: Callable[..., Any] | None = None,
    ) -> None:
        self.output_root = Path(output_root)
        self.status_callback = status_callback

    def run(
        self,
        files: list[UploadedMockFile],
        run_id: str | None = None,
        repo_path: str | None = None,
    ) -> Agent5RunResult:
        return run_agent5_graph(
            files,
            run_id=run_id,
            repo_path=repo_path,
            output_root=self.output_root,
            status_callback=self.status_callback,
        )

    def repair(self, source_run_id: str, repair_run_id: str | None = None) -> Agent5RunResult:
        return run_agent5_repair_graph(
            source_run_id,
            repair_run_id=repair_run_id,
            output_root=self.output_root,
            status_callback=self.status_callback,
        )

    def _legacy_run(self, files: list[UploadedMockFile], run_id: str | None = None) -> Agent5RunResult:
        safe_run_id = _safe_identifier(run_id) if run_id else _new_run_id()
        self._emit_status(
            safe_run_id,
            status="RUNNING",
            stage=Agent5Status.INITIALISED.value,
            message="Agent 5 run initialized",
            generation_attempts=0,
            max_generation_attempts=_max_generation_attempts(),
        )
        self._emit_status(
            safe_run_id,
            status="RUNNING",
            stage=Agent5Status.VALIDATING_INPUT.value,
            message="Loading uploaded files and building Agent 5 input context",
        )
        upstream_documents = self._load_upstream_documents(files)
        input_bundle = self._load_input_bundle(files, upstream_documents)
        input_bundle.upstream_documents = upstream_documents
        pipeline_id = _safe_pipeline_identifier(input_bundle.pipeline_id)
        paths = self._create_run_structure(safe_run_id)
        input_refs = self._persist_inputs(files, paths.input_dir)
        state = Agent5State(
            run_id=safe_run_id,
            status=Agent5Status.VALIDATING_INPUT,
            input_bundle=input_bundle,
            input_refs=input_refs,
            final_output_dir=paths.output_dir.as_posix(),
        )

        with agent_span(
            "etl_developer_generate",
            agent_name="etl_developer_agent",
            pipeline_id=pipeline_id,
            phase="generation",
            run_id=safe_run_id,
        ):
            contract = self._build_contract(state.input_bundle, safe_run_id, pipeline_id, paths)
            state.status = Agent5Status.FREEZING_CONTRACT
            state.build_contract = contract
            self._emit_status(
                safe_run_id,
                status="RUNNING",
                stage=Agent5Status.FREEZING_CONTRACT.value,
                message="Build contract frozen with canonical deployment settings",
                output_root=paths.output_dir.as_posix(),
                max_generation_attempts=contract.llm_config.repair_attempts,
            )

            state.status = Agent5Status.GENERATING
            self._emit_status(
                safe_run_id,
                status="RUNNING",
                stage=Agent5Status.GENERATING.value,
                message="Generating initial PySpark, DAG, Terraform, tests, and documentation artifacts",
                generation_attempts=1,
            )
            artifact_bundle = self._generate_artifact_bundle(contract)
            artifacts = generate_all_artifacts(contract, paths, artifact_bundle)
            state.generated_artifacts = artifacts

            state.status = Agent5Status.VALIDATING_OUTPUT
            self._emit_status(
                safe_run_id,
                status="RUNNING",
                stage=Agent5Status.VALIDATING_OUTPUT.value,
                message="Running structural and semantic quality gate validation",
                generation_attempts=1,
            )
            validation_results = validate_generated_artifacts(contract, paths.output_dir, artifacts)
            attempts_used = 1
            repair_history: list[dict[str, Any]] = []
            while (
                quality_gate(validation_results) == "FAIL"
                and contract.llm_config.enabled
                and attempts_used < contract.llm_config.repair_attempts
            ):
                attempts_used += 1
                repair_plan = _build_repair_plan(validation_results, attempts_used)
                repair_history.append(repair_plan)
                self._emit_status(
                    safe_run_id,
                    status="RUNNING",
                    stage="REPAIRING_OUTPUT",
                    message="Repairing generated artifacts using targeted validation failures",
                    generation_attempts=attempts_used,
                    failed_checks=repair_plan["failed_checks"],
                )
                artifact_bundle = self._repair_artifact_bundle(
                    contract,
                    artifact_bundle,
                    validation_results,
                    repair_plan,
                    attempts_used,
                )
                artifacts = generate_all_artifacts(contract, paths, artifact_bundle)
                state.generated_artifacts = artifacts
                self._emit_status(
                    safe_run_id,
                    status="RUNNING",
                    stage=Agent5Status.VALIDATING_OUTPUT.value,
                    message="Re-validating repaired generated artifacts",
                    generation_attempts=attempts_used,
                )
                validation_results = validate_generated_artifacts(contract, paths.output_dir, artifacts)

            manifest_ref = self._write_manifest(
                state,
                paths,
                validation_results,
                "PENDING",
                attempts_used,
                repair_history=repair_history,
            )
            manifest_results = validate_manifest_refs(Path(manifest_ref), artifacts)
            all_results = validation_results + manifest_results
            gate = quality_gate(all_results)
            recommended_action = _recommended_action(all_results, gate)
            report_ref = self._write_validation_report(paths, all_results, gate, recommended_action, repair_history)
            summary_ref = self._write_summary(paths, state, all_results, gate, recommended_action, repair_history)

            state.validation_results = all_results
            state.manifest_ref = manifest_ref
            state.status = Agent5Status.PUBLISHED if gate == "PASS" else Agent5Status.FAILED
            self._emit_status(
                safe_run_id,
                status=state.status.value,
                stage=state.status.value,
                message="Agent 5 run completed" if gate == "PASS" else "Agent 5 run failed quality gate",
                quality_gate=gate,
                recommended_action=recommended_action,
                generation_attempts=attempts_used,
                output_root=paths.output_dir.as_posix(),
                manifest_ref=manifest_ref,
                validation_report_ref=report_ref,
                summary_ref=summary_ref,
                failed_checks=[result.check_name for result in all_results if result.status == "FAIL"],
            )
            manifest_ref = self._write_manifest(
                state,
                paths,
                all_results,
                gate,
                attempts_used,
                recommended_action,
                repair_history,
            )
            set_span_attributes(
                **{
                    "agent5.run_id": safe_run_id,
                    "agent5.quality_gate": gate,
                    "agent5.artifact_count": len(artifacts),
                    "agent5.llm_enabled": contract.llm_config.enabled,
                    "agent5.llm_model": contract.llm_config.model,
                    "agent5.generation_attempts": attempts_used,
                }
            )

        return Agent5RunResult(
            run_id=safe_run_id,
            status="PUBLISHED" if gate == "PASS" else "FAILED",
            quality_gate=gate,  # type: ignore[arg-type]
            output_root=paths.output_dir.as_posix(),
            manifest_ref=manifest_ref,
            validation_report_ref=report_ref,
            summary_ref=summary_ref,
            artifacts=artifacts,
            recommended_action=recommended_action,
        )

    def _emit_status(
        self,
        run_id: str,
        *,
        status: str,
        stage: str,
        message: str,
        **metadata: Any,
    ) -> None:
        if not self.status_callback:
            return
        self.status_callback(run_id, status=status, stage=stage, message=message, **metadata)

    def _load_input_bundle(
        self,
        files: list[UploadedMockFile],
        upstream_documents: list[SourceDocument],
    ) -> Agent5InputBundle:
        if not files:
            raise Agent5InputError("At least one uploaded mock input file is required")

        json_files = [file for file in files if file.filename.lower().endswith(".json")]
        if not json_files and not should_use_openai():
            raise Agent5InputError("At least one .json file containing the Agent 5 input bundle is required")

        errors: list[str] = []
        for file in json_files:
            try:
                payload = json.loads(file.content.decode("utf-8"))
                if _looks_like_upstream_json_document(payload):
                    errors.append(f"{file.filename}: upstream JSON document, not a direct Agent 5 input bundle")
                    continue
                return Agent5InputBundle.model_validate(payload)
            except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
                errors.append(f"{file.filename}: {exc}")

        if should_use_openai() and upstream_documents:
            try:
                return OpenAIInputSynthesizer(model=_agent5_model()).synthesize(upstream_documents)
            except Agent5LLMError as exc:
                if _strict_llm_mode():
                    raise
                errors.append(str(exc))

        if not json_files:
            raise Agent5InputError("At least one .json file containing the Agent 5 input bundle is required")
        raise Agent5InputError("No valid Agent 5 input bundle found. " + " | ".join(errors))

    def _load_upstream_documents(self, files: list[UploadedMockFile]) -> list[SourceDocument]:
        documents: list[SourceDocument] = []
        for file in files:
            content = _decode_text(file)
            if content is None:
                continue
            documents.append(
                SourceDocument(
                    filename=file.filename,
                    document_type=_classify_document(file.filename, content),
                    content=_truncate(content, 20000),
                )
            )
        return documents

    def _create_run_structure(self, run_id: str) -> RunPaths:
        run_root = self.output_root / run_id
        paths = RunPaths(
            run_root=run_root,
            input_dir=run_root / "input",
            output_dir=run_root / "output",
            dags_dir=run_root / "output" / "dags",
            docs_json_dir=run_root / "output" / "docs" / "json",
            docs_readme_dir=run_root / "output" / "docs" / "readme",
            manifest_dir=run_root / "output" / "manifest",
            pyspark_dir=run_root / "output" / "pyspark",
            terraform_dir=run_root / "output" / "terraform",
            tests_dir=run_root / "output" / "tests",
        )
        for path in paths.model_dump().values():
            if isinstance(path, Path):
                path.mkdir(parents=True, exist_ok=True)
        return paths

    def _persist_inputs(self, files: list[UploadedMockFile], input_dir: Path) -> list[str]:
        refs: list[str] = []
        for file in files:
            safe_name = _safe_filename(file.filename)
            destination = input_dir / safe_name
            destination.write_bytes(file.content)
            refs.append(destination.as_posix())
        return refs

    def _build_contract(
        self,
        input_bundle: Agent5InputBundle,
        run_id: str,
        pipeline_id: str,
        paths: RunPaths,
    ) -> BuildContract:
        return BuildContract(
            run_id=run_id,
            pipeline_id=pipeline_id,
            pipeline_name=input_bundle.pipeline_name or pipeline_id.replace("_", " ").title(),
            dag_id=f"{pipeline_id}_dag",
            pyspark_job_file=f"{pipeline_id}_job.py",
            dag_file=f"{pipeline_id}_dag.py",
            test_file=f"test_{pipeline_id}_transformations.py",
            terraform_files=["main.tf", "variables.tf"],
            output_root=paths.output_dir.as_posix(),
            schedule=_normalize_schedule(input_bundle.orchestration.schedule),
            retries=input_bundle.orchestration.retries,
            target_stack=input_bundle.target_stack,
            source=input_bundle.source,
            target=input_bundle.target,
            transformations=input_bundle.transformations,
            quality_rules=input_bundle.quality_rules,
            infrastructure=_normalize_infrastructure(input_bundle.infrastructure, pipeline_id),
            sample_data=input_bundle.sample_data,
            pipelines=input_bundle.pipelines or _extract_pipelines_from_documents(input_bundle.upstream_documents),
            upstream_documents=input_bundle.upstream_documents,
            llm_config=LLMConfig(
                enabled=should_use_openai(),
                provider="openai" if should_use_openai() else "template",
                model=_agent5_model(),
                repair_attempts=_max_repair_attempts(),
            ),
        )

    def _generate_artifact_bundle(self, contract: BuildContract) -> GeneratedArtifactBundle:
        if not contract.llm_config.enabled:
            return build_template_bundle(contract)
        try:
            return OpenAIArtifactGenerator(model=contract.llm_config.model).generate(contract)
        except Agent5LLMError:
            if _strict_llm_mode():
                raise
            return build_template_bundle(contract)

    def _repair_artifact_bundle(
        self,
        contract: BuildContract,
        artifact_bundle: GeneratedArtifactBundle,
        validation_results: list[ValidationResult],
        repair_plan: dict[str, Any],
        attempt_number: int,
    ) -> GeneratedArtifactBundle:
        try:
            set_span_attributes(**{"agent5.repair_attempt": attempt_number})
            return OpenAIArtifactGenerator(model=contract.llm_config.model).repair(
                contract,
                artifact_bundle,
                validation_results,
                repair_plan,
            )
        except Agent5LLMError:
            if _strict_llm_mode():
                raise
            return artifact_bundle

    def _write_manifest(
        self,
        state: Agent5State,
        paths: RunPaths,
        validation_results: list[ValidationResult],
        quality_gate: str,
        generation_attempts: int,
        recommended_action: str = "NEEDS_AGENT5_RERUN",
        repair_history: list[dict[str, Any]] | None = None,
    ) -> str:
        manifest_path = paths.manifest_dir / "agent5_manifest.json"
        contract = state.build_contract
        payload = {
            "run_id": state.run_id,
            "agent_name": "etl_developer_agent",
            "status": state.status.value,
            "quality_gate": quality_gate,
            "recommended_action": recommended_action,
            "generation_attempts": generation_attempts,
            "prompt_version": PROMPT_VERSION,
            "quality_gate_policy_version": QUALITY_GATE_POLICY_VERSION,
            "model": contract.llm_config.model if contract else None,
            "llm_enabled": contract.llm_config.enabled if contract else False,
            "repair_history": repair_history or [],
            "input_refs": state.input_refs,
            "build_contract": contract.model_dump() if contract else None,
            "artifacts": [artifact.model_dump() for artifact in state.generated_artifacts],
            "validation_results": [result.model_dump() for result in validation_results],
            "traceability": {
                "source": "standalone_agent5_mock_input",
                "recommended_action": recommended_action,
            },
        }
        manifest_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        return manifest_path.as_posix()

    def _write_validation_report(
        self,
        paths: RunPaths,
        validation_results: list[ValidationResult],
        gate: str,
        recommended_action: str,
        repair_history: list[dict[str, Any]],
    ) -> str:
        report_path = paths.docs_json_dir / "agent5_validation_report.json"
        payload = {
            "quality_gate": gate,
            "recommended_action": recommended_action,
            "quality_gate_policy_version": QUALITY_GATE_POLICY_VERSION,
            "repair_history": repair_history,
            "results": [result.model_dump() for result in validation_results],
        }
        report_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        return report_path.as_posix()

    def _write_summary(
        self,
        paths: RunPaths,
        state: Agent5State,
        validation_results: list[ValidationResult],
        gate: str,
        recommended_action: str,
        repair_history: list[dict[str, Any]],
    ) -> str:
        summary_path = paths.docs_readme_dir / "agent5_summary.md"
        failures = [result for result in validation_results if result.status == "FAIL"]
        artifact_lines = "\n".join(
            f"- `{artifact.artifact_type}`: `{artifact.path}`" for artifact in state.generated_artifacts
        )
        failure_text = "None" if not failures else "\n".join(f"- {failure.message}" for failure in failures)
        repair_text = (
            "None"
            if not repair_history
            else "\n".join(
                f"- Attempt {item['attempt']}: {', '.join(item['target_artifacts']) or 'unknown'}"
                for item in repair_history
            )
        )
        content = f"""# Agent 5 Run Summary

Run ID: `{state.run_id}`

Quality Gate: `{gate}`

Recommended Action: `{recommended_action}`

## Artifacts
{artifact_lines}

## Validation Failures
{failure_text}

## Repair History
{repair_text}
"""
        summary_path.write_text(content, encoding="utf-8")
        return summary_path.as_posix()


def _new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"agent5_{stamp}_{uuid.uuid4().hex[:8]}"


def _safe_identifier(value: str | None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (value or "").strip())
    cleaned = cleaned.strip("_")
    if not cleaned:
        raise Agent5InputError("Identifier must contain at least one letter or number")
    return cleaned.lower()



def _safe_pipeline_identifier(value: str | None) -> str:
    cleaned = _safe_identifier(value)
    original = (value or "").strip().lower()
    if original and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", original):
        return original
    return cleaned
def _safe_filename(value: str) -> str:
    name = Path(value).name
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._")
    if not cleaned:
        raise Agent5InputError("Uploaded filename is not usable")
    return cleaned


def _agent5_model() -> str:
    return __import__("os").getenv("AGENT5_OPENAI_MODEL", DEFAULT_AGENT5_MODEL)


def _strict_llm_mode() -> bool:
    return __import__("os").getenv("AGENT5_LLM_STRICT", "false").lower() in {"1", "true", "yes"}


def _max_generation_attempts() -> int:
    raw_value = __import__("os").getenv("AGENT5_MAX_GENERATION_ATTEMPTS", "5")
    try:
        value = int(raw_value)
    except ValueError:
        return 5
    return min(max(value, 1), 8)


def _max_repair_attempts() -> int:
    raw_value = __import__("os").getenv("AGENT5_MAX_REPAIR_ATTEMPTS")
    if raw_value is not None:
        try:
            value = int(raw_value)
        except ValueError:
            return 2
        return min(max(value, 1), 8)
    return min(_max_generation_attempts(), 2)


def _normalize_schedule(schedule: str) -> str:
    value = (schedule or "").strip()
    if not value:
        return "@daily"

    lower = value.lower()
    if lower in {"@once", "@hourly", "@daily", "@weekly", "@monthly", "@yearly", "@annually"}:
        return lower

    if _looks_like_cron(value):
        return value

    daily_time_match = re.search(r"\b([01]?\d|2[0-3])(?::([0-5]\d))?\s*(?:utc)?\s*daily\b", lower)
    if daily_time_match:
        hour = int(daily_time_match.group(1))
        minute = int(daily_time_match.group(2) or "0")
        return f"{minute} {hour} * * *"

    daily_at_match = re.search(r"\bdaily\s+(?:at\s+)?([01]?\d|2[0-3])(?::([0-5]\d))?\s*(?:utc)?\b", lower)
    if daily_at_match:
        hour = int(daily_at_match.group(1))
        minute = int(daily_at_match.group(2) or "0")
        return f"{minute} {hour} * * *"

    if lower in {"daily", "every day", "once daily"}:
        return "@daily"
    if lower in {"hourly", "every hour"}:
        return "@hourly"
    return value


def _looks_like_cron(value: str) -> bool:
    parts = value.split()
    return len(parts) in {5, 6, 7}


def _normalize_infrastructure(infrastructure: dict[str, Any], pipeline_id: str) -> dict[str, Any]:
    normalized = dict(infrastructure or {})
    buckets = normalized.get("gcs_buckets")
    if isinstance(buckets, dict):
        normalized["gcs_buckets"] = {
            key: _normalize_gcs_bucket_name(str(value), pipeline_id, key)
            for key, value in buckets.items()
        }
    return normalized


def _extract_pipelines_from_documents(documents: list[SourceDocument]) -> list[dict[str, Any]]:
    for document in documents:
        try:
            payload = json.loads(document.content)
        except json.JSONDecodeError:
            continue
        pipelines = payload.get("pipelines") if isinstance(payload, dict) else None
        if isinstance(pipelines, list):
            return [pipeline for pipeline in pipelines if isinstance(pipeline, dict)]
    return []


def _looks_like_upstream_json_document(payload: object) -> bool:
    return (
        isinstance(payload, dict)
        and ("document_type" in payload or "document_id" in payload)
        and not {"pipeline_id", "target_stack", "transformations"}.issubset(payload)
    )


def _normalize_gcs_bucket_name(name: str, pipeline_id: str, bucket_role: str) -> str:
    value = (name or "").strip().lower().replace("_", "-")
    value = re.sub(r"[^a-z0-9.-]+", "-", value).strip(".-")
    if not value:
        value = f"{pipeline_id.replace('_', '-')}-{bucket_role}"
    return value


def _build_repair_plan(validation_results: list[ValidationResult], attempt_number: int) -> dict[str, Any]:
    failures = gate_blocking_failures(validation_results)
    target_artifacts = sorted({_artifact_scope_for_failure(result) for result in failures})
    return {
        "attempt": attempt_number,
        "strategy": "targeted_repair",
        "target_artifacts": [artifact for artifact in target_artifacts if artifact != "unknown"],
        "failed_checks": [result.check_name for result in failures],
        "failure_messages": [result.message for result in failures],
    }


def _artifact_scope_for_failure(result: ValidationResult) -> str:
    if result.path:
        lower_path = result.path.lower()
        if "/dags/" in lower_path or "\\dags\\" in lower_path:
            return "airflow_dag"
        if "/pyspark/" in lower_path or "\\pyspark\\" in lower_path:
            return "pyspark_job"
        if "/terraform/" in lower_path or "\\terraform\\" in lower_path:
            return "terraform"
        if "/tests/" in lower_path or "\\tests\\" in lower_path:
            return "pytest_tests"
        if "developer_notes" in lower_path:
            return "developer_notes"

    check_name = result.check_name
    if check_name.startswith("dag_"):
        return "airflow_dag"
    if check_name.startswith("pyspark_"):
        return "pyspark_job"
    if check_name.startswith("terraform_"):
        return "terraform"
    if check_name.startswith("tests_"):
        return "pytest_tests"
    return "unknown"


def _recommended_action(validation_results: list[ValidationResult], gate: str) -> str:
    if gate == "PASS":
        return "ACCEPTABLE_FOR_REVIEW"

    failed_names = {result.check_name for result in validation_results if result.status == "FAIL"}
    if any(name.startswith("input_") or "contract" in name for name in failed_names):
        return "NEEDS_UPSTREAM_REVIEW"
    return "NEEDS_AGENT5_RERUN"


def _decode_text(file: UploadedMockFile) -> str | None:
    try:
        return file.content.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _classify_document(filename: str, content: str) -> str:
    lower = f"{filename}\n{content[:1000]}".lower()
    if "technical specification" in lower or "tech spec" in lower:
        return "technical_specification"
    if "functional specification" in lower or "functional spec" in lower:
        return "functional_specification"
    if "future-state" in lower or "future state" in lower:
        return "future_state_brief"
    if "migration plan" in lower or "architecture" in lower:
        return "migration_plan"
    if filename.lower().endswith(".json"):
        return "structured_mock_input"
    return "supporting_context"


def _truncate(content: str, limit: int) -> str:
    if len(content) <= limit:
        return content
    return content[:limit] + "\n...[truncated by Agent 5 input loader]..."
