"""Derive a conservative manifest when the orchestrator did not provide one."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

import yaml


MIGRATION_UNIT_CLASSES = {"migration_program"}
PIPELINE_CONFIG_FILENAMES = {"pipeline.yaml", "pipeline.yml"}
DECLARED_JOB_SOURCE_TYPE = "pipeline_declared_job"


def re_safe(value: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in value).strip("_") or "legacy"


def classify_source_record(source: dict[str, Any]) -> str:
    """Classify a source record before deciding whether it is a migration job."""
    file_path = str(source.get("file_path") or source.get("path") or "").lower()
    language = str(source.get("language") or "").lower()
    parser = str(source.get("parser_used") or "").lower()
    suffix = Path(file_path).suffix.lower()
    name = Path(file_path).name.lower()

    if "copybook" in language or parser == "cobol_copybook" or suffix in {".cpy", ".copy"}:
        return "copybook_contract"
    if suffix in {".json", ".avsc", ".xsd"} and any(token in file_path for token in ("schema", "json", "xml")):
        return "schema_contract"
    if suffix in {".cbl", ".cob", ".cobol"} or language == "cobol" or parser == "cobol":
        return "migration_program"
    if "service" in name and suffix in {".xml", ".yaml", ".yml", ".json"}:
        return "service_contract"
    if suffix in {".gradle", ".pom", ".sln", ".csproj", ".vcxproj"} or name in {
        "makefile",
        "dockerfile",
        "package.json",
        "build.gradle",
        "settings.gradle",
        "pom.xml",
    }:
        return "build_file"
    if any(token in file_path for token in ("/test/", "\\test\\", "/tests/", "\\tests\\")) or name.startswith("test_"):
        return "test"
    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".kt", ".java", ".xml"} and any(
        token in file_path for token in ("res/", "layout", "drawable", "android", "ios", "ui")
    ):
        return "ui_or_mobile_asset"
    if suffix in {".properties", ".conf", ".config", ".ini", ".env", ".yaml", ".yml", ".xml"}:
        return "config"
    return "unknown_supporting_artifact"


def _workflow_records_from_analysis(analysis_report: dict[str, Any]) -> list[dict[str, Any]]:
    execution_metadata = analysis_report.get("execution_metadata")
    if isinstance(execution_metadata, dict):
        orchestration_metadata = execution_metadata.get("orchestration_metadata")
        if isinstance(orchestration_metadata, dict):
            workflows = orchestration_metadata.get("workflows")
            if isinstance(workflows, list):
                records = [
                    workflow
                    for workflow in workflows
                    if isinstance(workflow, dict)
                    and str(workflow.get("name") or "").strip()
                ]
                if records:
                    return records

    workflow_session_metadata = analysis_report.get("workflow_session_metadata")
    if isinstance(workflow_session_metadata, dict):
        workflows = workflow_session_metadata.get("workflows") or workflow_session_metadata.get("sessions")
        if isinstance(workflows, list):
            return [
                workflow
                for workflow in workflows
                if isinstance(workflow, dict)
                and str(workflow.get("name") or workflow.get("workflow_id") or workflow.get("session_name") or "").strip()
            ]

    return []


def _source_type_from_analysis(analysis_report: dict[str, Any]) -> str:
    legacy_sources = analysis_report.get("legacy_sources")
    if not isinstance(legacy_sources, list):
        return "legacy_workflow"
    source_markers = {
        str(source.get("parser_used") or source.get("language") or "").strip().lower()
        for source in legacy_sources
        if isinstance(source, dict)
    }
    source_markers.discard("")
    if not source_markers:
        return "legacy_workflow"
    if len(source_markers) == 1:
        return f"{re_safe(next(iter(source_markers)))}_workflow"
    return "mixed_legacy_workflow"


def _job_type_from_workflow(workflow: dict[str, Any]) -> str:
    name = str(workflow.get("name") or workflow.get("workflow_id") or workflow.get("session_name") or "").lower()
    task_instances = workflow.get("task_instances", [])
    if not isinstance(task_instances, list):
        task_instances = []
    task_text = " ".join(
        str(task.get("task_type") or task.get("task_name") or task.get("name") or "")
        for task in task_instances
        if isinstance(task, dict)
    ).lower()
    text = f"{name} {task_text}"
    if any(token in text for token in ("quality", "validate", "recon")):
        return "quality"
    if any(token in text for token in ("ingest", "land", "extract", "source")):
        return "ingest"
    if any(token in text for token in ("export", "publish", "write")):
        return "export"
    if "session" in text or "transform" in text or "mapping" in text:
        return "transform"
    return "legacy_workflow"


def _legacy_sources(analysis_report: dict[str, Any]) -> list[dict[str, Any]]:
    legacy_sources = analysis_report.get("legacy_sources")
    if not isinstance(legacy_sources, list):
        return []
    return [source for source in legacy_sources if isinstance(source, dict)]


def _source_ref(source: dict[str, Any]) -> str:
    return str(
        source.get("file_path")
        or source.get("relative_path")
        or source.get("path")
        or source.get("absolute_path")
        or ""
    ).replace("\\", "/")


def _workspace_root_from_analysis_ref(analysis_report_ref: str) -> Path | None:
    path = Path(analysis_report_ref)
    if path.name and path.parent.name == "context" and path.parent.parent.name == "output":
        return path.parent.parent.parent
    return None


def _candidate_source_paths(
    source: dict[str, Any],
    analysis_report: dict[str, Any],
    analysis_report_ref: str,
) -> list[Path]:
    """Return likely filesystem locations for a source record in local/Docker runs."""
    candidates: list[Path] = []
    ref = _source_ref(source)

    for key in ("absolute_path", "relative_path", "path", "file_path"):
        value = source.get(key)
        if value:
            candidates.append(Path(str(value)))

    source_root = analysis_report.get("source_ingestion", {}).get("source_root")
    if source_root and ref:
        candidates.append(Path(str(source_root)) / ref)

    workspace_root = _workspace_root_from_analysis_ref(analysis_report_ref)
    if workspace_root and ref:
        candidates.extend(
            [
                workspace_root / "input" / "agent_1_source" / ref,
                workspace_root / ref,
            ]
        )

    unique: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate)
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def _source_text(
    source: dict[str, Any],
    analysis_report: dict[str, Any],
    analysis_report_ref: str,
) -> str | None:
    for key in ("content", "raw_content", "source_text", "text"):
        value = source.get(key)
        if isinstance(value, str) and value.strip():
            return value

    for candidate in _candidate_source_paths(source, analysis_report, analysis_report_ref):
        try:
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8")
        except OSError:
            continue
    return None


def _yaml_job_items(value: Any) -> list[tuple[str | None, dict[str, Any]]]:
    if isinstance(value, list):
        return [
            (None, item)
            for item in value
            if isinstance(item, dict)
        ]
    if isinstance(value, dict):
        items: list[tuple[str | None, dict[str, Any]]] = []
        for key, item in value.items():
            if isinstance(item, dict):
                items.append((str(key), item))
            else:
                items.append((str(key), {"name": str(key), "command": item}))
        return items
    return []


def _looks_like_pipeline_job_config(
    parsed: dict[str, Any],
    ref: str,
    job_items: list[tuple[str | None, dict[str, Any]]],
) -> bool:
    name = PurePosixPath(ref).name.lower()
    if name in PIPELINE_CONFIG_FILENAMES:
        return True
    if any(parsed.get(key) for key in ("pipeline_id", "source_systems", "target_tables")):
        return True
    job_contract_keys = {"path", "file", "script", "sql", "type", "job_type", "inputs", "outputs"}
    return any(job_contract_keys.intersection(job) for _, job in job_items)


def _as_string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item is not None and str(item).strip()]
    if value is None:
        return []
    if str(value).strip():
        return [str(value)]
    return []


def _job_ref_from_config(config_ref: str, job_path: str | None) -> str | None:
    if not job_path:
        return None
    normalized_job_path = str(job_path).replace("\\", "/").strip()
    if not normalized_job_path:
        return None
    if normalized_job_path.startswith("/") or ":" in PurePosixPath(normalized_job_path).parts[0]:
        return normalized_job_path
    base = PurePosixPath(config_ref).parent
    return str(base / normalized_job_path)


def _declared_job_type(job: dict[str, Any], job_ref: str | None) -> str:
    declared = str(job.get("type") or job.get("job_type") or "").strip()
    if declared:
        return declared
    suffix = Path(job_ref or "").suffix.lower()
    if suffix in {".sql", ".py", ".pyspark", ".scala", ".r"}:
        return "transform"
    if suffix in {".sh", ".ksh", ".bat", ".ps1"}:
        return "script"
    return "legacy_job"


def _declared_pipeline_manifests(
    analysis_report: dict[str, Any],
    analysis_report_ref: str,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Extract jobs declared in YAML pipeline configs without promoting random files."""
    derived_pipelines: list[dict[str, Any]] = []
    job_source_refs: set[str] = set()
    fallback_pipeline_id = str(analysis_report.get("pipeline_id") or "derived-pipeline").strip()

    for source in _legacy_sources(analysis_report):
        ref = _source_ref(source)
        suffix = Path(ref).suffix.lower()
        if suffix not in {".yaml", ".yml"}:
            continue

        text = _source_text(source, analysis_report, analysis_report_ref)
        if not text:
            continue
        try:
            parsed = yaml.safe_load(text)
        except yaml.YAMLError:
            continue
        if not isinstance(parsed, dict):
            continue

        job_items = _yaml_job_items(parsed.get("jobs"))
        if not job_items:
            continue
        if not _looks_like_pipeline_job_config(parsed, ref, job_items):
            continue

        pipeline_id = str(
            parsed.get("pipeline_id")
            or parsed.get("id")
            or parsed.get("name")
            or PurePosixPath(ref).parent.name
            or fallback_pipeline_id
        ).strip()
        pipeline_name = str(parsed.get("name") or pipeline_id).strip()
        dependencies = _as_string_list(parsed.get("dependencies") or parsed.get("depends_on"))
        jobs: list[dict[str, Any]] = []
        seen_job_ids: set[str] = set()

        for key, job in job_items:
            raw_job_id = job.get("job_id") or job.get("id") or job.get("name") or key
            job_id = str(raw_job_id or "").strip()
            if not job_id or job_id in seen_job_ids:
                continue
            seen_job_ids.add(job_id)

            job_path = job.get("path") or job.get("file") or job.get("script") or job.get("sql")
            job_ref = _job_ref_from_config(ref, str(job_path) if job_path else None)
            source_refs = [item for item in (job_ref, ref) if item]
            job_source_refs.update(source_refs)
            jobs.append(
                {
                    "job_id": job_id,
                    "name": str(job.get("name") or job_id),
                    "type": _declared_job_type(job, job_ref),
                    "source_type": DECLARED_JOB_SOURCE_TYPE,
                    "source_refs": source_refs,
                    "inputs": _as_string_list(job.get("inputs")),
                    "outputs": _as_string_list(job.get("outputs")),
                    "declared_order": len(jobs) + 1,
                }
            )

        if jobs:
            derived_pipelines.append(
                {
                    "pipeline_id": pipeline_id,
                    "name": pipeline_name,
                    "description": str(parsed.get("description") or ""),
                    "dependencies": dependencies,
                    "schedule": parsed.get("schedule"),
                    "source_systems": _as_string_list(parsed.get("source_systems")),
                    "target_tables": _as_string_list(parsed.get("target_tables")),
                    "jobs": jobs,
                    "supporting_artifacts": [],
                }
            )

    return derived_pipelines, job_source_refs


def derive_manifest_from_analysis(
    analysis_report: dict[str, Any],
    analysis_report_ref: str,
) -> dict[str, Any]:
    """Derive a manifest without turning every repository asset into a job."""
    pipeline_id = str(analysis_report.get("pipeline_id") or "derived-pipeline").strip()
    pipeline_name = str(analysis_report.get("pipeline_name") or pipeline_id).strip()
    source_type = _source_type_from_analysis(analysis_report)
    workflow_records = _workflow_records_from_analysis(analysis_report)
    jobs: list[dict[str, Any]] = []
    pipelines: list[dict[str, Any]] = []
    job_source_refs: set[str] = set()

    if workflow_records:
        for workflow in workflow_records:
            name = str(
                workflow.get("name")
                or workflow.get("workflow_id")
                or workflow.get("session_name")
            ).strip()
            jobs.append(
                {
                    "job_id": name,
                    "name": name,
                    "type": _job_type_from_workflow(workflow),
                    "source_type": source_type,
                    "source_refs": [analysis_report_ref],
                }
            )
        pipelines = [
            {
                "pipeline_id": pipeline_id,
                "name": pipeline_name,
                "description": (
                    "Derived manifest from Agent 1 workflow metadata because "
                    "MMISGlobalState.manifest_ref was missing or unavailable."
                ),
                "dependencies": [],
                "jobs": jobs,
                "supporting_artifacts": [],
            }
        ]
    else:
        pipelines, job_source_refs = _declared_pipeline_manifests(
            analysis_report,
            analysis_report_ref,
        )

    if not workflow_records and not pipelines:
        seen_jobs: set[str] = set()
        for source in _legacy_sources(analysis_report):
            classification = classify_source_record(source)
            if classification not in MIGRATION_UNIT_CLASSES:
                continue
            file_path = str(source.get("file_path") or source.get("path") or "")
            job_id = Path(file_path).stem
            if not job_id or job_id in seen_jobs:
                continue
            seen_jobs.add(job_id)
            jobs.append(
                {
                    "job_id": job_id,
                    "name": job_id,
                    "type": "transform" if classification == "migration_program" else "service",
                    "source_type": classification,
                    "source_refs": [file_path],
                }
            )
        pipelines = [
            {
                "pipeline_id": pipeline_id,
                "name": pipeline_name,
                "description": (
                    "Derived manifest from Agent 1 legacy analysis report because "
                    "MMISGlobalState.manifest_ref was missing or unavailable."
                ),
                "dependencies": [],
                "jobs": jobs,
                "supporting_artifacts": [],
            }
        ]

    supporting_artifacts: list[dict[str, Any]] = []
    for source in _legacy_sources(analysis_report):
        ref = _source_ref(source)
        if ref in job_source_refs:
            continue
        classification = classify_source_record(source)
        if classification in MIGRATION_UNIT_CLASSES:
            continue
        supporting_artifacts.append(
            {
                "artifact_id": Path(str(source.get("file_path") or source.get("path") or "artifact")).name,
                "classification": classification,
                "source_ref": source.get("file_path") or source.get("path"),
                "language": source.get("language"),
                "parser_used": source.get("parser_used"),
            }
        )

    if pipelines:
        pipelines[0]["supporting_artifacts"] = supporting_artifacts

    warnings = []
    if not any(pipeline.get("jobs") for pipeline in pipelines):
        warnings.append(
            "No reliable migration units were found in workflow metadata or approved source classes."
        )

    return {
        "manifest_version": "1.0",
        "source": analysis_report_ref,
        "derived_by": "agent_4.manifest_derivation",
        "manifest_quality_warnings": warnings,
        "pipelines": pipelines,
    }
