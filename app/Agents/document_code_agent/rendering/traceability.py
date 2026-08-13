"""Traceability helpers for Agent 2 generated artifacts."""
from __future__ import annotations

from typing import Any

from ..schemas.migration_context import MigrationContextState


def _model_extra(item: Any, key: str) -> Any:
    if hasattr(item, "model_dump"):
        return item.model_dump().get(key)
    if isinstance(item, dict):
        return item.get(key)
    return getattr(item, key, None)


def _source_file_map(state: MigrationContextState) -> dict[str, str]:
    return {
        src.file_id: src.file_path
        for src in state.analysis_package.repository_manifest
    }


def _source_ref_from_step(step: Any | None) -> str | None:
    if not step or not getattr(step, "evidence", None):
        return None
    return step.evidence.source_ref


def _confidence_from_step(step: Any | None) -> str | None:
    if not step or not getattr(step, "evidence", None):
        return None
    return step.evidence.confidence


def _append(
    rows: list[dict[str, Any]],
    *,
    artifact: str,
    section: str,
    generated_item: str,
    triggered_by: str,
    source_file_id: str | None = None,
    source_file_path: str | None = None,
    source_ref: str | None = None,
    confidence: str | None = None,
    note: str | None = None,
) -> None:
    rows.append(
        {
            "artifact": artifact,
            "section": section,
            "generated_item": generated_item,
            "triggered_by": triggered_by,
            "source_file_id": source_file_id,
            "source_file_path": source_file_path,
            "source_ref": source_ref,
            "confidence": confidence,
            "note": note,
        }
    )


def build_traceability_matrix(state: MigrationContextState) -> list[dict[str, Any]]:
    """Build a machine-readable map from generated items to Agent 1 inputs."""
    ap = state.analysis_package
    tsd = state.technical_spec_draft
    fsd = state.functional_spec_draft
    rows: list[dict[str, Any]] = []
    source_files = _source_file_map(state)
    steps_by_id = {step.step_id: step for step in ap.transformation_metadata}

    for src in ap.repository_manifest:
        _append(
            rows,
            artifact="technical_spec",
            section="1.1 Source Inventory",
            generated_item=src.file_path,
            triggered_by="analysis_package.repository_manifest[]",
            source_file_id=src.file_id,
            source_file_path=src.file_path,
            source_ref=src.file_id,
            confidence="High" if src.parser_used else None,
            note=f"Parsed by {src.parser_used}" if src.parser_used else None,
        )

    for schema in tsd.schema_definitions:
        source_schema = next(
            (item for item in ap.schema_catalog if item.table == schema.table),
            None,
        )
        source_file_id = _model_extra(source_schema, "source_file_id")
        source_ref = _model_extra(source_schema, "source_ref") or source_file_id
        _append(
            rows,
            artifact="technical_spec",
            section="3. Schema Definitions",
            generated_item=schema.table,
            triggered_by="analysis_package.schema_catalog[]",
            source_file_id=source_file_id,
            source_file_path=source_files.get(source_file_id) if source_file_id else None,
            source_ref=source_ref,
            confidence=_model_extra(source_schema, "confidence"),
        )

    for position, step_id in enumerate(tsd.execution_order.order, start=1):
        step = steps_by_id.get(step_id)
        source_file_id = getattr(step, "source_file_id", None) if step else None
        _append(
            rows,
            artifact="technical_spec",
            section="2. Execution Order & Dependencies",
            generated_item=f"{position}. {step_id}",
            triggered_by="analysis_package.transformation_metadata[]",
            source_file_id=source_file_id,
            source_file_path=source_files.get(source_file_id) if source_file_id else None,
            source_ref=_source_ref_from_step(step),
            confidence=_confidence_from_step(step),
        )

    for row in tsd.lineage:
        step = steps_by_id.get(row.via_step or "")
        source_file_id = getattr(step, "source_file_id", None) if step else None
        _append(
            rows,
            artifact="technical_spec",
            section="4. Column/Table Lineage",
            generated_item=f"{row.target_table}.{row.target_column}",
            triggered_by="analysis_package.column_lineage[]",
            source_file_id=source_file_id,
            source_file_path=source_files.get(source_file_id) if source_file_id else None,
            source_ref=_source_ref_from_step(step),
            confidence=_confidence_from_step(step),
            note=f"via_step={row.via_step}" if row.via_step else None,
        )

    for step in ap.transformation_metadata:
        source_file_id = step.source_file_id
        _append(
            rows,
            artifact="technical_spec",
            section="4.1 Transformation Step Catalog",
            generated_item=step.step_id,
            triggered_by="analysis_package.transformation_metadata[]",
            source_file_id=source_file_id,
            source_file_path=source_files.get(source_file_id) if source_file_id else None,
            source_ref=_source_ref_from_step(step),
            confidence=_confidence_from_step(step),
        )

    for block in tsd.pseudocode:
        step = steps_by_id.get(block.step_id)
        source_file_id = getattr(step, "source_file_id", None) if step else None
        _append(
            rows,
            artifact="technical_spec",
            section="5. Transformation Logic (Pseudocode)",
            generated_item=block.step_id,
            triggered_by="technical_spec_draft.pseudocode[] + analysis_package.transformation_metadata[]",
            source_file_id=source_file_id,
            source_file_path=source_files.get(source_file_id) if source_file_id else None,
            source_ref=_source_ref_from_step(step),
            confidence=block.confidence or _confidence_from_step(step),
        )

    for issue in tsd.dq_issues:
        _append(
            rows,
            artifact="technical_spec",
            section="7. Known Data Quality Issues",
            generated_item=issue.issue_id,
            triggered_by="analysis_package.dq_metadata[] or anti_patterns_summary.details[]",
            source_ref=issue.location,
            confidence=issue.severity,
            note=issue.description,
        )

    for index, constraint in enumerate(fsd.constraints, start=1):
        rule_id = constraint.business_rule_id or f"br_{index:03d}"
        _append(
            rows,
            artifact="functional_spec",
            section="5. Business Constraints",
            generated_item=constraint.constraint_id,
            triggered_by=f"analysis_package.business_rules[{rule_id}]",
            source_ref=constraint.origin_source_ref or constraint.origin,
            confidence=constraint.evidence_status,
            note=constraint.description,
        )

    if fsd.data_flow_narrative:
        for index, narrative_step in enumerate(fsd.data_flow_narrative.steps, start=1):
            source_step = ap.transformation_metadata[index - 1] if index <= len(ap.transformation_metadata) else None
            source_file_id = getattr(source_step, "source_file_id", None) if source_step else None
            _append(
                rows,
                artifact="functional_spec",
                section="2. Data Flow Narrative",
                generated_item=f"narrative_step_{index}",
                triggered_by="functional_spec_draft.data_flow_narrative.steps[] + analysis_package.transformation_metadata[]",
                source_file_id=source_file_id,
                source_file_path=source_files.get(source_file_id) if source_file_id else None,
                source_ref=_source_ref_from_step(source_step),
                confidence=_confidence_from_step(source_step),
                note=narrative_step,
            )

    for question in ap.open_questions:
        question_dump = question.model_dump() if hasattr(question, "model_dump") else {}
        _append(
            rows,
            artifact="functional_spec",
            section="8. Open Questions for Stakeholder Review",
            generated_item=question.question_id,
            triggered_by="analysis_package.open_questions[]",
            source_ref=question_dump.get("source_ref") or question_dump.get("field"),
            confidence=question_dump.get("severity") or "HITL",
            note=question.description,
        )

    return rows


def traceability_markdown_rows(
    state: MigrationContextState,
    artifact: str,
    limit: int = 120,
) -> tuple[list[list[str]], int]:
    matrix = [
        row
        for row in build_traceability_matrix(state)
        if row.get("artifact") == artifact
    ]
    rows = [
        [
            row.get("section") or "_n/a_",
            row.get("generated_item") or "_n/a_",
            row.get("triggered_by") or "_n/a_",
            row.get("source_ref") or row.get("source_file_id") or "_n/a_",
            row.get("confidence") or "_n/a_",
        ]
        for row in matrix[:limit]
    ]
    return rows, max(len(matrix) - len(rows), 0)
