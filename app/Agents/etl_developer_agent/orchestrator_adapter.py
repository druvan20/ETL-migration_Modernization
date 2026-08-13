from __future__ import annotations

import json
import logging
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.Agents.etl_developer_agent.models import UploadedMockFile
from app.Agents.etl_developer_agent.runner import Agent5Runner
from app.Agents.orchestrator.run_logging import append_agent_log
from app.mmis_global_state import MMISGlobalState


logger = logging.getLogger(__name__)

REQUIRED_INPUT_REFS: tuple[str, ...] = (
    "build_spec_ref",
    "migration_plan_ref",
)

OPTIONAL_INPUT_REFS: tuple[str, ...] = (
    "analysis_report_ref",
    "technical_spec_ref",
    "functional_spec_ref",
    "metadata_sidecar_ref",
    "future_state_brief_ref",
    "adrs_ref",
    "architecture_diagram_ref",
    "diagram_ref",
    "final_artifacts_ref",
)


def run(state: MMISGlobalState) -> MMISGlobalState:
    """Run Agent 5 from the global orchestrator contract."""

    workspace = Path(state.workspace_path or f"workspace/{state.run_id}")
    _validate_required_refs(state)

    files = [_build_handoff_file(state, workspace)]
    files.extend(_load_input_files(state))

    repo_path = _resolve_repo_path(state, workspace)
    with tempfile.TemporaryDirectory(prefix=f"agent5_{state.run_id}_") as staging_dir:
        append_agent_log(
            state,
            "agent_5",
            "agent5_adapter_start",
            output_root=Path(staging_dir).as_posix(),
            input_files=[file.filename for file in files],
            repo_path=repo_path,
        )
        result = Agent5Runner(
            output_root=Path(staging_dir),
            status_callback=_status_callback(state, workspace),
        ).run(
            files,
            run_id=state.run_id,
            repo_path=repo_path,
        )
        published_manifest_ref = _publish_delivery_outputs(result, workspace)

    updated = state.model_copy(deep=True)
    updated.final_artifacts_ref = published_manifest_ref

    if result.status != "PUBLISHED" or result.quality_gate != "PASS":
        message = (
            "Agent 5 generated artifacts did not pass quality gate: "
            f"status={result.status}, quality_gate={result.quality_gate}, "
            f"manifest_ref={published_manifest_ref}, "
            f"recommended_action={result.recommended_action}"
        )
        append_agent_log(
            updated,
            "agent_5",
            "agent5_quality_gate_failed",
            status=result.status,
            quality_gate=result.quality_gate,
            recommended_action=result.recommended_action,
            manifest_ref=published_manifest_ref,
            validation_report_ref=_published_result_ref(
                result.validation_report_ref,
                result.output_root,
                workspace / "output",
            ),
            summary_ref=_published_result_ref(
                result.summary_ref,
                result.output_root,
                workspace / "output",
            ),
            message=message,
        )
        logger.warning(
            "event=agent5_quality_gate_failed run_id=%s status=%s quality_gate=%s recommended_action=%s manifest_ref=%s",
            updated.run_id,
            result.status,
            result.quality_gate,
            result.recommended_action,
            published_manifest_ref,
        )
        if Path(published_manifest_ref).is_file():
            return updated

        raise RuntimeError(message)

    return updated


def _status_callback(state: MMISGlobalState, workspace: Path):
    def callback(
        run_id: str,
        *,
        status: str,
        stage: str,
        message: str,
        **metadata: Any,
    ) -> None:
        metadata_summary = _metadata_summary(metadata)
        append_agent_log(
            state,
            "agent_5",
            "agent5_stage",
            agent5_run_id=run_id,
            status=status,
            stage=stage,
            message=message,
            **metadata_summary,
        )
        logger.info(
            "event=agent5_stage run_id=%s agent5_run_id=%s status=%s stage=%s message=%s metadata=%s",
            state.run_id,
            run_id,
            status,
            stage,
            message,
            metadata_summary,
        )
        _publish_snapshot_from_status(
            state,
            workspace,
            status=status,
            stage=stage,
            message=message,
            metadata=metadata_summary,
        )

    return callback


def _metadata_summary(metadata: dict[str, Any]) -> dict[str, Any]:
    summary = dict(metadata)
    failed_checks = summary.get("failed_checks")
    if isinstance(failed_checks, list):
        summary["failed_check_count"] = len(failed_checks)
        summary["failed_checks"] = failed_checks[:20]
    return summary


def _publish_snapshot_from_status(
    state: MMISGlobalState,
    workspace: Path,
    *,
    status: str,
    stage: str,
    message: str,
    metadata: dict[str, Any],
) -> None:
    output_root = metadata.get("output_root")
    if not output_root or stage not in SNAPSHOT_STAGES:
        return

    try:
        manifest_ref = _publish_delivery_snapshot(
            Path(str(output_root)),
            workspace,
            state,
            status=status,
            stage=stage,
            message=message,
        )
    except Exception:
        logger.warning(
            "event=agent5_snapshot_publish_failed run_id=%s stage=%s output_root=%s",
            state.run_id,
            stage,
            output_root,
            exc_info=True,
        )
        return

    if not manifest_ref:
        return

    if state.final_artifacts_ref != manifest_ref:
        state.final_artifacts_ref = manifest_ref
        _persist_partial_state(state)

    append_agent_log(
        state,
        "agent_5",
        "agent5_snapshot_published",
        status=status,
        stage=stage,
        manifest_ref=manifest_ref,
        message="Agent 5 generated artifact snapshot published to workspace.",
    )


def _persist_partial_state(state: MMISGlobalState) -> None:
    try:
        from app.Agents.orchestrator.persistence import save_state

        save_state(state)
    except Exception:
        logger.warning(
            "event=agent5_partial_state_persist_failed run_id=%s final_artifacts_ref=%s",
            state.run_id,
            state.final_artifacts_ref,
            exc_info=True,
        )


DELIVERY_DIRS: tuple[str, ...] = (
    "dags",
    "pyspark",
    "terraform",
    "tests",
    "manifest",
)

SNAPSHOT_STAGES: frozenset[str] = frozenset(
    {
        "VALIDATING_OUTPUT",
        "REPAIRING_OUTPUT",
        "PUBLISHED",
        "FAILED",
    }
)


def _publish_delivery_outputs(result: Any, workspace: Path) -> str:
    source_output = Path(result.output_root)
    target_output = workspace / "output"
    if not source_output.is_dir():
        return result.manifest_ref

    _copy_delivery_outputs(source_output, target_output)

    source_manifest = _resolve_ref(result.manifest_ref)
    target_manifest = target_output / "manifest" / source_manifest.name
    if source_manifest.is_file():
        _write_published_manifest(source_manifest, target_manifest, source_output, target_output)

    return target_manifest.as_posix() if target_manifest.is_file() else result.manifest_ref


def _publish_delivery_snapshot(
    source_output: Path,
    workspace: Path,
    state: MMISGlobalState,
    *,
    status: str,
    stage: str,
    message: str,
) -> str | None:
    if not source_output.is_dir():
        return None

    target_output = workspace / "output"
    _copy_delivery_outputs(source_output, target_output)

    target_manifest = target_output / "manifest" / "agent5_manifest.json"
    source_manifest = source_output / "manifest" / "agent5_manifest.json"
    if source_manifest.is_file():
        _write_published_manifest(source_manifest, target_manifest, source_output, target_output)
    elif _has_delivery_files(target_output):
        _write_snapshot_manifest(
            target_manifest,
            target_output,
            state,
            status=status,
            stage=stage,
            message=message,
        )

    return target_manifest.as_posix() if target_manifest.is_file() else None


def _copy_delivery_outputs(source_output: Path, target_output: Path) -> None:
    for directory_name in DELIVERY_DIRS:
        _replace_tree(source_output / directory_name, target_output / directory_name)

    _copy_tree_contents(source_output / "docs" / "json", target_output / "docs" / "json")
    _copy_tree_contents(source_output / "docs" / "readme", target_output / "docs" / "readme")
    _replace_tree(source_output / "agent5_context", target_output / "context" / "agent5_context")


def _has_delivery_files(target_output: Path) -> bool:
    return any(
        any((target_output / directory_name).rglob("*.*"))
        for directory_name in ("dags", "pyspark", "terraform", "tests")
    )


def _write_snapshot_manifest(
    target_manifest: Path,
    target_output: Path,
    state: MMISGlobalState,
    *,
    status: str,
    stage: str,
    message: str,
) -> None:
    payload = {
        "run_id": state.run_id,
        "agent_name": "etl_developer_agent",
        "orchestration_engine": "langgraph",
        "status": status,
        "stage": stage,
        "quality_gate": None,
        "recommended_action": "VALIDATION_IN_PROGRESS",
        "message": message,
        "snapshot": True,
        "snapshot_reason": "Generated artifacts were published before final Agent 5 validation completed.",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "published_output_root": target_output.as_posix(),
        "artifacts": _discover_published_artifacts(target_output),
        "validation_results": [],
        "traceability": {
            "source": "agent5_generated_artifact_snapshot",
            "run_id": state.run_id,
            "stage": stage,
        },
    }
    target_manifest.parent.mkdir(parents=True, exist_ok=True)
    target_manifest.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _discover_published_artifacts(target_output: Path) -> list[dict[str, str]]:
    artifact_patterns: tuple[tuple[str, str, str], ...] = (
        ("pyspark_job", "pyspark", "*.py"),
        ("airflow_dag", "dags", "*.py"),
        ("terraform", "terraform", "*.tf"),
        ("pytest_scaffold", "tests", "test_*.py"),
        ("developer_notes", "docs/readme", "*.md"),
        ("validation_report", "docs/json", "*.json"),
    )
    artifacts: list[dict[str, str]] = []
    for artifact_type, directory_name, pattern in artifact_patterns:
        for path in sorted((target_output / directory_name).glob(pattern)):
            if path.is_file():
                artifacts.append(
                    {
                        "artifact_type": artifact_type,
                        "path": path.as_posix(),
                        "status": "generated",
                    }
                )
    return artifacts


def _replace_tree(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)


def _copy_tree_contents(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    destination.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        target = destination / item.name
        if item.is_dir():
            _replace_tree(item, target)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def _write_published_manifest(
    source_manifest: Path,
    target_manifest: Path,
    source_output: Path,
    target_output: Path,
) -> None:
    try:
        payload = json.loads(source_manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        target_manifest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_manifest, target_manifest)
        return

    source_prefix = source_output.as_posix()
    target_prefix = target_output.as_posix()
    payload = _rewrite_manifest_refs(payload, source_prefix, target_prefix)
    if isinstance(payload, dict):
        payload["published_output_root"] = target_prefix

    target_manifest.parent.mkdir(parents=True, exist_ok=True)
    target_manifest.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _rewrite_manifest_refs(value: Any, source_prefix: str, target_prefix: str) -> Any:
    if isinstance(value, dict):
        return {key: _rewrite_manifest_refs(item, source_prefix, target_prefix) for key, item in value.items()}
    if isinstance(value, list):
        return [_rewrite_manifest_refs(item, source_prefix, target_prefix) for item in value]
    if isinstance(value, str) and source_prefix in value:
        return value.replace(source_prefix, target_prefix)
    return value


def _published_result_ref(ref: str | None, source_output: str, target_output: Path) -> str | None:
    if not ref:
        return None
    source_prefix = Path(source_output).as_posix()
    target_prefix = target_output.as_posix()
    ref_text = str(ref)
    if source_prefix in ref_text:
        return ref_text.replace(source_prefix, target_prefix)
    return ref_text


def _validate_required_refs(state: MMISGlobalState) -> None:
    missing = [
        field_name
        for field_name in REQUIRED_INPUT_REFS
        if not getattr(state, field_name)
    ]
    if missing:
        raise ValueError(
            "Agent 5 requires upstream Agent 4 artifacts before generation: "
            + ", ".join(missing)
        )


def _load_input_files(state: MMISGlobalState) -> list[UploadedMockFile]:
    files: list[UploadedMockFile] = []
    for field_name in REQUIRED_INPUT_REFS + OPTIONAL_INPUT_REFS:
        ref = getattr(state, field_name)
        if not ref:
            continue
        path = _resolve_ref(ref)
        if not path.exists() or not path.is_file():
            if field_name in REQUIRED_INPUT_REFS:
                raise FileNotFoundError(f"Required Agent 5 input not found: {field_name}={ref}")
            continue
        files.append(
            UploadedMockFile(
                filename=f"{field_name}__{path.name}",
                content=path.read_bytes(),
            )
        )
    return files


def _build_handoff_file(state: MMISGlobalState, workspace: Path) -> UploadedMockFile:
    build_spec = _read_json_ref(state.build_spec_ref)
    handoff = {
        "document_type": "generic_portfolio_build_context",
        "normalization_strategy": "generic_portfolio_job_inventory",
        "run_id": state.run_id,
        "pipeline_id": _pipeline_id_from_state(state, build_spec),
        "pipeline_name": state.target_config.get("pipeline_name") or _pipeline_id_from_state(state, build_spec),
        "target_config": state.target_config,
        "upstream_refs": {
            field_name: getattr(state, field_name)
            for field_name in REQUIRED_INPUT_REFS + OPTIONAL_INPUT_REFS
            if getattr(state, field_name)
        },
        "pipeline_technical_mapping": [
            {
                "pipeline_id": _pipeline_id_from_state(state, build_spec),
                "target_jobs": _target_jobs_from_build_spec(build_spec),
            }
        ],
        "job_level_migration_actions": _job_actions_from_build_spec(build_spec),
        "business_capabilities": _business_capabilities_from_build_spec(build_spec),
    }

    handoff_path = workspace / "output" / "context" / "agent5_orchestrator_handoff.json"
    handoff_path.parent.mkdir(parents=True, exist_ok=True)
    handoff_path.write_text(json.dumps(handoff, indent=2, sort_keys=True), encoding="utf-8")

    return UploadedMockFile(
        filename="agent5_orchestrator_handoff.json",
        content=json.dumps(handoff, indent=2, sort_keys=True).encode("utf-8"),
    )


def _target_jobs_from_build_spec(build_spec: dict[str, Any]) -> list[dict[str, Any]]:
    units = build_spec.get("implementation_units")
    if not isinstance(units, list):
        return []

    jobs: list[dict[str, Any]] = []
    for index, unit in enumerate(units, start=1):
        if not isinstance(unit, dict):
            continue
        job_id = str(
            unit.get("unit_id")
            or unit.get("job_id")
            or unit.get("pipeline_id")
            or f"implementation_unit_{index}"
        )
        jobs.append(
            {
                "job_id": job_id,
                "source_job_name": unit.get("source_job_name") or unit.get("pipeline_id") or job_id,
                "source_type": unit.get("source_type") or "legacy_etl",
                "target_component": unit.get("target_component") or "pyspark_job",
                "target_outputs": _as_list(unit.get("outputs")) or _as_list(unit.get("target_outputs")),
                "implementation_note": unit.get("description") or unit.get("implementation_note"),
                "acceptance_criteria": _as_list(unit.get("acceptance_criteria")),
                "business_rule_ids": _as_list(unit.get("business_rule_ids")),
                "inputs": _as_list(unit.get("inputs")),
                "phase": unit.get("phase"),
            }
        )
    return jobs


def _job_actions_from_build_spec(build_spec: dict[str, Any]) -> dict[str, list[str]]:
    actions: dict[str, list[str]] = {}
    for job in _target_jobs_from_build_spec(build_spec):
        job_id = str(job.get("job_id"))
        notes = [
            str(value)
            for value in (
                job.get("implementation_note"),
                *job.get("acceptance_criteria", []),
            )
            if value
        ]
        actions[job_id] = notes or ["Generate target PySpark, DAG, Terraform, and tests from Agent 4 build spec."]
    return actions


def _business_capabilities_from_build_spec(build_spec: dict[str, Any]) -> list[dict[str, Any]]:
    capabilities: list[dict[str, Any]] = []
    for job in _target_jobs_from_build_spec(build_spec):
        if job.get("acceptance_criteria"):
            capabilities.append(
                {
                    "name": f"{job['job_id']} implementation acceptance",
                    "source_outputs": job.get("target_outputs", []),
                    "acceptance_criteria": job.get("acceptance_criteria", []),
                }
            )
    return capabilities


def _pipeline_id_from_state(state: MMISGlobalState, build_spec: dict[str, Any]) -> str:
    value = (
        state.target_config.get("pipeline_name")
        or build_spec.get("pipeline_id")
        or state.run_id
    )
    return str(value)


def _read_json_ref(ref: str | None) -> dict[str, Any]:
    if not ref:
        return {}
    path = _resolve_ref(ref)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _resolve_repo_path(state: MMISGlobalState, workspace: Path) -> str | None:
    candidates = [
        state.target_config.get("repo_path"),
        (state.target_config.get("source") or {}).get("repo_path")
        if isinstance(state.target_config.get("source"), dict)
        else None,
        workspace / "input" / "agent_1_source",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate)
        if path.exists() and path.is_dir():
            return path.as_posix()
    return None


def _resolve_ref(ref: str) -> Path:
    path = Path(ref)
    if path.is_absolute():
        return path
    return Path.cwd() / path


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]
