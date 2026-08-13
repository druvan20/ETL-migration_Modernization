# filename: rendering/metadata_sidecar.py

"""Build the machine-readable metadata sidecar for Agent 3 consumption."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
from typing import Any

from ..config import settings
from ..schemas.migration_context import MigrationContextState
from .traceability import build_traceability_matrix


def _file_sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_file_map(state: MigrationContextState) -> dict[str, str]:
    return {
        src.file_id: src.file_path
        for src in state.analysis_package.repository_manifest
    }


def _lineage_quality(state: MigrationContextState) -> dict[str, Any]:
    rows = state.technical_spec_draft.lineage
    wildcard_rows = [
        r for r in rows
        if r.target_column == "*" or "*" in r.source_columns
    ]
    return {
        "input_column_lineage_entries": len(state.analysis_package.column_lineage),
        "rendered_lineage_rows": len(rows),
        "wildcard_lineage_rows": len(wildcard_rows),
        "is_column_level": bool(rows) and not wildcard_rows,
        "quality": "column_level" if rows and not wildcard_rows else "table_level_fallback",
    }


def _pii_inventory(state: MigrationContextState) -> list[dict[str, Any]]:
    return [
        {"table": s.table, "pii_columns": list(s.pii_columns)}
        for s in state.analysis_package.schema_catalog
        if s.pii_columns
    ]


def _transformation_step_summary(state: MigrationContextState) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    source_files = _source_file_map(state)
    for step in state.analysis_package.transformation_metadata:
        out.append(
            {
                "step_id": step.step_id,
                "segment_id": step.segment_id,
                "source_file_id": step.source_file_id,
                "source_file_path": (
                    source_files.get(step.source_file_id)
                    if step.source_file_id
                    else None
                ),
                "operation_type": step.operation_type,
                "source_tables": step.source_tables,
                "target_tables": step.target_tables,
                "filter_predicates": step.filter_predicates,
                "join_conditions": step.join_conditions,
                "aggregations": step.aggregations,
                "confidence": step.evidence.confidence if step.evidence else None,
                "source_ref": step.evidence.source_ref if step.evidence else None,
                "anti_patterns": step.anti_patterns_detected,
            }
        )
    return out


def _business_constraint_summary(state: MigrationContextState) -> list[dict[str, Any]]:
    rule_by_id = {r.rule_id: r for r in state.analysis_package.business_rules}
    out: list[dict[str, Any]] = []
    for index, constraint in enumerate(state.functional_spec_draft.constraints, start=1):
        business_rule_id = constraint.business_rule_id
        if not business_rule_id and constraint.constraint_id.upper().startswith("BC-"):
            business_rule_id = f"br_{index:03d}"
        rule = rule_by_id.get(business_rule_id or "")
        out.append(
            {
                "constraint_id": constraint.constraint_id,
                "business_rule_id": business_rule_id,
                "description": constraint.description,
                "priority": constraint.priority,
                "evidence_status": constraint.evidence_status,
                "origin": constraint.origin,
                "origin_source_ref": constraint.origin_source_ref
                or (rule.source_ref if rule else None),
                "migration_note": constraint.migration_note,
                "flagged_for_review": bool(rule.flagged_for_review) if rule else None,
            }
        )
    return out


def _value_present(value: Any) -> bool:
    return value not in (None, "", [])


def _scale_profile_status(state: MigrationContextState) -> dict[str, Any]:
    ap = state.analysis_package
    profile = ap.operational_profile or {}
    schema_has_rows = any(
        s.row_count_estimate or s.row_count_peak
        for s in ap.schema_catalog
    )
    required_fields = [
        "frequency",
        "avg_runtime_minutes",
        "p99_runtime_minutes",
        "sla_minutes",
        "daily_row_volume",
        "peak_row_volume",
        "concurrency_observed",
    ]
    missing_fields = [
        field
        for field in required_fields
        if not _value_present(profile.get(field))
        and not _value_present(getattr(ap.execution_metadata, field, None))
    ]
    has_volume_profile = schema_has_rows or _value_present(profile.get("daily_row_volume")) or _value_present(profile.get("peak_row_volume"))
    has_runtime_profile = any(
        _value_present(getattr(ap.execution_metadata, field, None))
        or _value_present(profile.get(field))
        for field in ("avg_runtime_minutes", "p99_runtime_minutes", "sla_minutes")
    )
    return {
        "has_schema_row_counts": schema_has_rows,
        "has_volume_profile": has_volume_profile,
        "has_runtime_profile": has_runtime_profile,
        "missing_fields": missing_fields,
        "operational_profile": profile,
    }


def _target_context_status(state: MigrationContextState) -> dict[str, Any]:
    context = state.analysis_package.target_context or {}
    required_fields = [
        "target_cloud",
        "target_runtime_preference",
        "target_storage_preference",
        "target_orchestrator_preference",
        "raw_retention_days",
        "curated_retention_days",
        "archive_retention_days",
        "purge_policy",
    ]
    missing_fields = [
        field for field in required_fields if not _value_present(context.get(field))
    ]
    return {
        "has_target_platform_context": all(
            _value_present(context.get(field))
            for field in (
                "target_cloud",
                "target_runtime_preference",
                "target_storage_preference",
                "target_orchestrator_preference",
            )
        ),
        "has_retention_context": all(
            _value_present(context.get(field))
            for field in (
                "raw_retention_days",
                "curated_retention_days",
                "archive_retention_days",
            )
        ),
        "missing_fields": missing_fields,
        "target_context": context,
    }


def _agent3_readiness(state: MigrationContextState) -> dict[str, Any]:
    lineage = _lineage_quality(state)
    coverage = state.analysis_package.coverage_metrics or {}
    scale = _scale_profile_status(state)
    target = _target_context_status(state)
    unresolved_reviews = len(state.analysis_package.open_questions) + len(
        state.technical_spec_draft.low_confidence_flags
    )
    has_pii = bool(_pii_inventory(state))
    has_scale_profile = scale["has_volume_profile"] and scale["has_runtime_profile"]
    blockers: list[str] = []
    cautions: list[str] = []
    if not lineage["is_column_level"]:
        cautions.append(
            "Column lineage was not supplied by Agent 1; Agent 2 rendered table-level fallback rows."
        )
    if unresolved_reviews:
        cautions.append("Low-confidence items or open questions require orchestrator HITL review.")
    if has_pii:
        cautions.append("PII columns are present and must drive target security design.")
    if not has_scale_profile:
        blockers.append(
            "Scale profile is incomplete; HITL must provide row volume, runtime, SLA, frequency, and concurrency before target sizing."
        )
    if not target["has_target_platform_context"]:
        cautions.append("Target platform preferences are missing and should be confirmed before future-state design.")
    if not target["has_retention_context"]:
        cautions.append("Retention and purge policy are missing and should be confirmed for architecture and governance design.")
    if coverage.get("meets_threshold") is False:
        blockers.append(
            "Field-level coverage is below the required threshold; Agent 1 analysis must be remediated or explicitly approved."
        )

    return {
        "ready_for_agent3_after_hitl": not blockers,
        "ready_for_business_analysis": not blockers,
        "ready_for_code_generation": (
            not blockers
            and lineage["is_column_level"]
            and unresolved_reviews == 0
        ),
        "requires_orchestrator_approval": True,
        "blockers": blockers,
        "cautions": cautions,
        "lineage_quality": lineage["quality"],
        "has_pii": has_pii,
        "has_scale_profile": has_scale_profile,
        "scale_profile_status": scale,
        "target_context_status": target,
        "code_generation_blockers": [
            *(
                []
                if lineage["is_column_level"]
                else ["Column-level lineage is unavailable; only table-level fallback lineage was rendered."]
            ),
            *(
                []
                if unresolved_reviews == 0
                else ["Open questions or low-confidence items require orchestrator HITL resolution before code generation."]
            ),
            *(
                []
                if coverage.get("meets_threshold") is not False
                else ["Field-level coverage is below the required threshold for production-quality code generation."]
            ),
            *(
                []
                if has_scale_profile
                else ["Scale profile is incomplete; code generation cannot finalise partitioning, resource sizing, or SLA policies."]
            ),
        ],
    }


def build_metadata_sidecar(
    state: MigrationContextState,
    version: int,
    tech_path: Path,
    func_path: Path,
) -> dict[str, Any]:
    ap = state.analysis_package
    return {
        "pipeline_id": ap.pipeline_id,
        "report_id": ap.report_id,
        "run_id": state.run_id,
        "agent_name": settings.agent_name,
        "agent_version": settings.agent_version,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "version_number": version,
        "source_analysis": {
            "generated_at_utc": ap.generated_at_utc,
            "generated_by": ap.generated_by,
            "source_ingestion": ap.source_ingestion,
            "artifacts_produced": ap.artifacts_produced,
        },
        "artifacts": {
            "technical_spec": {
                "path": str(tech_path),
                "size_bytes": tech_path.stat().st_size if tech_path.exists() else 0,
                "sha256": _file_sha256(tech_path),
            },
            "functional_spec": {
                "path": str(func_path),
                "size_bytes": func_path.stat().st_size if func_path.exists() else 0,
                "sha256": _file_sha256(func_path),
            },
        },
        "input_artifact_versions": {
            "analysis_package_schema_version": ap.schema_version,
            "schema_catalog_entries": len(ap.schema_catalog),
            "column_lineage_entries": len(ap.column_lineage),
            "transformation_steps": len(ap.transformation_metadata),
            "business_rules": len(ap.business_rules),
            "dq_metadata_entries": len(ap.dq_metadata),
            "error_metadata_entries": len(ap.error_handling_metadata),
        },
        "execution_metadata": ap.execution_metadata.model_dump(),
        "operational_profile": ap.operational_profile,
        "target_context": ap.target_context,
        "orchestrator_rework_instruction": ap.orchestrator_rework_instruction,
        "coverage_metrics": ap.coverage_metrics,
        "anti_patterns_summary": ap.anti_patterns_summary,
        "schema_inventory": [s.model_dump() for s in ap.schema_catalog],
        "pii_inventory": _pii_inventory(state),
        "transformation_steps": _transformation_step_summary(state),
        "business_rules": [r.model_dump() for r in ap.business_rules],
        "business_constraints": _business_constraint_summary(state),
        "stakeholders": [s.model_dump() for s in ap.stakeholders],
        "kpis": [k.model_dump() for k in ap.kpis],
        "operational_requirements": [
            item.model_dump() for item in ap.operational_requirements
        ],
        "compliance_context": [
            item.model_dump() for item in ap.compliance_context
        ],
        "migration_success_criteria": [
            item.model_dump() for item in ap.migration_success_criteria
        ],
        "lineage_quality": _lineage_quality(state),
        "traceability_matrix": build_traceability_matrix(state),
        "token_usage": state.token_usage_total,
        "llm_call_count": state.token_usage_total.get("llm_call_count", 0),
        "low_confidence_elements": [
            f.model_dump() for f in state.technical_spec_draft.low_confidence_flags
        ],
        "cross_validation": [
            r.model_dump() for r in state.cross_validation_results
        ],
        "open_questions": [q.model_dump() for q in ap.open_questions],
        "approval_gate": state.approval_gate.model_dump(mode="json"),
        "agent3_readiness": _agent3_readiness(state),
        "agent_phase_status": state.agent_phase_status.value,
    }
