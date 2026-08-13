"""Build JSON versions of Agent 2 specification artifacts."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..config import settings
from ..schemas.migration_context import MigrationContextState
from .traceability import build_traceability_matrix


def _source_analysis(state: MigrationContextState) -> dict[str, Any]:
    ap = state.analysis_package
    return {
        "report_id": ap.report_id,
        "generated_at_utc": ap.generated_at_utc,
        "generated_by": ap.generated_by,
        "source_ingestion": ap.source_ingestion,
        "artifacts_produced": ap.artifacts_produced,
    }


def _base_payload(
    state: MigrationContextState,
    version: int,
    artifact_type: str,
) -> dict[str, Any]:
    ap = state.analysis_package
    return {
        "schema_version": "1.0.0",
        "artifact_type": artifact_type,
        "pipeline_id": ap.pipeline_id,
        "report_id": ap.report_id,
        "spec_version": f"v{version}",
        "version_number": version,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "generated_by": {
            "agent_name": settings.agent_name,
            "agent_version": settings.agent_version,
        },
        "source_analysis": _source_analysis(state),
        "coverage_metrics": ap.coverage_metrics,
        "operational_profile": ap.operational_profile,
        "target_context": ap.target_context,
        "open_questions": [q.model_dump() for q in ap.open_questions],
    }


def build_technical_spec_json(
    state: MigrationContextState,
    version: int,
) -> dict[str, Any]:
    """Return the machine-readable technical specification artifact."""
    matrix = [
        row
        for row in build_traceability_matrix(state)
        if row.get("artifact") == "technical_spec"
    ]
    return {
        **_base_payload(state, version, "technical_specification"),
        "source_inventory": [
            src.model_dump() for src in state.analysis_package.repository_manifest
        ],
        "technical_spec": state.technical_spec_draft.model_dump(),
        "traceability_matrix": matrix,
        "cross_validation": [
            row.model_dump() for row in state.cross_validation_results
        ],
        "cross_validation_warnings": [
            row.model_dump() for row in state.cross_validation_warnings
        ],
    }


def build_functional_spec_json(
    state: MigrationContextState,
    version: int,
) -> dict[str, Any]:
    """Return the machine-readable functional specification artifact."""
    matrix = [
        row
        for row in build_traceability_matrix(state)
        if row.get("artifact") == "functional_spec"
    ]
    return {
        **_base_payload(state, version, "functional_specification"),
        "functional_spec": state.functional_spec_draft.model_dump(),
        "business_rules": [
            rule.model_dump() for rule in state.analysis_package.business_rules
        ],
        "stakeholders": [
            stakeholder.model_dump()
            for stakeholder in state.analysis_package.stakeholders
        ],
        "kpis": [kpi.model_dump() for kpi in state.analysis_package.kpis],
        "operational_requirements": [
            item.model_dump()
            for item in state.analysis_package.operational_requirements
        ],
        "compliance_context": [
            item.model_dump()
            for item in state.analysis_package.compliance_context
        ],
        "migration_success_criteria": [
            item.model_dump()
            for item in state.analysis_package.migration_success_criteria
        ],
        "traceability_matrix": matrix,
    }
