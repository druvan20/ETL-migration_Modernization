# filename: nodes/node1_validation.py

"""Node 1 — Input Validation.

Runs 12 deterministic checks against the analysis_package. On failure, raises
StructuredValidationError; on success, opens the root trace span and advances
the state machine.
"""
from __future__ import annotations

from typing import Callable

from ..config import settings
from ..errors import StructuredValidationError
from ..observability.tracer import get_tracer
from ..schemas.analysis_package import AnalysisPackage
from ..schemas.migration_context import AgentPhaseStatus, MigrationContextState


def _check(name: str, predicate: Callable[[AnalysisPackage], bool]) -> tuple[str, Callable]:
    return name, predicate


def _build_checks() -> list[tuple[str, Callable[[AnalysisPackage], bool]]]:
    return [
        _check("validate_pydantic_schema", lambda p: isinstance(p, AnalysisPackage)),
        _check("validate_repository_manifest", lambda p: len(p.repository_manifest) > 0),
        _check("validate_schema_catalog", lambda p: len(p.schema_catalog) > 0),
        _check(
            "validate_column_lineage",
            lambda p: len(p.column_lineage) > 0
            or len(p.transformation_metadata) > 0,  # derivable downstream
        ),
        _check(
            "validate_execution_metadata",
            lambda p: p.execution_metadata is not None
            and (
                p.execution_metadata.frequency is not None
                or len(p.execution_metadata.topological_order) > 0
                or len(p.transformation_metadata) > 0
            ),
        ),
        _check(
            "validate_transformation_metadata",
            lambda p: len(p.transformation_metadata) > 0,
        ),
        _check("validate_business_rules", lambda p: isinstance(p.business_rules, list)),
        _check(
            "validate_dq_metadata",
            lambda p: isinstance(p.dq_metadata, list),
        ),
        _check(
            "validate_error_handling_metadata",
            lambda p: isinstance(p.error_handling_metadata, list),
        ),
        _check(
            "validate_dependency_graphs",
            lambda p: p.dependency_graphs is not None
            and (
                len(p.dependency_graphs.nodes) > 0
                or len(p.dependency_graphs.edges) > 0
                or len(p.table_data_lineage) > 0
            ),
        ),
        _check(
            "validate_confidence_scores",
            lambda p: len(p.confidence_scores) >= 1,
        ),
        _check(
            "validate_open_questions",
            lambda p: isinstance(p.open_questions, list),
        ),
    ]


def node1_validate_inputs(state: MigrationContextState) -> MigrationContextState:
    """Validate the Legacy Analysis Package in full."""
    tracer = get_tracer(run_id=state.run_id, pipeline_id=state.pipeline_id)
    state.agent_phase_status = AgentPhaseStatus.VALIDATING

    missing: list[str] = []
    checks = _build_checks()

    with tracer.span("node1.input_validation", pipeline_id=state.pipeline_id):
        for name, predicate in checks:
            try:
                ok = bool(predicate(state.analysis_package))
            except Exception as exc:  # noqa: BLE001
                ok = False
                tracer.event("validation.exception", check=name, error=str(exc))
            tracer.event("validation.result", check=name, passed=ok)
            if not ok:
                missing.append(name)

        if missing:
            tracer.event("validation.failed", missing_fields=missing)
            state.agent_phase_status = AgentPhaseStatus.FAILED
            state.errors.append(
                {"node": "node1", "missing_fields": missing}
            )
            raise StructuredValidationError(missing_fields=missing)

        # Log counts on success
        ap = state.analysis_package
        tracer.event(
            "validation.passed",
            schema_objects=len(ap.schema_catalog),
            lineage_entries=len(ap.column_lineage),
            execution_steps=len(ap.transformation_metadata),
            dq_rules=len(ap.dq_metadata),
            error_patterns=len(ap.error_handling_metadata),
            business_rules=len(ap.business_rules),
            open_questions=len(ap.open_questions),
        )

    state.checkpoint(settings.checkpoint_dir, "node1_validated")
    return state
