# filename: rendering/tech_spec_renderer.py

"""Render the Technical Specification draft into Markdown."""
from __future__ import annotations

from datetime import datetime, timezone

from ..config import settings
from ..schemas.migration_context import MigrationContextState
from .traceability import traceability_markdown_rows


def _cell(value: object) -> str:
    if value is None:
        return "_n/a_"
    text = str(value).replace("\n", "<br>").strip()
    return text or "_n/a_"


def _join(values: list[object] | None) -> str:
    return ", ".join(_cell(v) for v in (values or []) if v is not None) or "_none_"


def _source_file_map(state: MigrationContextState) -> dict[str, str]:
    return {
        src.file_id: src.file_path
        for src in state.analysis_package.repository_manifest
    }


def _uses_lineage_fallback(state: MigrationContextState) -> bool:
    rows = state.technical_spec_draft.lineage
    return any(r.target_column == "*" or "*" in r.source_columns for r in rows)


def _lineage_handoff_note(state: MigrationContextState) -> list[str]:
    if _uses_lineage_fallback(state):
        return [
            "Lineage caveat",
            "Wildcard lineage rows are suitable for business analysis and architecture risk assessment, but not direct code generation.",
        ]
    return [
        "Lineage quality",
        "Column-level lineage is available from Agent 1 and can be used by Agent 3 for target mapping, subject to HITL approval gates.",
    ]


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return "_None_\n"
    sep = "|".join(["---"] * len(headers))
    body = "\n".join("| " + " | ".join(_cell(c) for c in r) + " |" for r in rows)
    return f"| {' | '.join(headers)} |\n|{sep}|\n{body}\n"


def _value_present(value: object) -> bool:
    return value not in (None, "", [])


def _profile_value(state: MigrationContextState, field: str) -> object:
    ap = state.analysis_package
    value = ap.operational_profile.get(field)
    if _value_present(value):
        return value
    return getattr(ap.execution_metadata, field, None)


def _scale_missing_fields(state: MigrationContextState) -> list[str]:
    fields = [
        "frequency",
        "avg_runtime_minutes",
        "p99_runtime_minutes",
        "sla_minutes",
        "daily_row_volume",
        "peak_row_volume",
        "concurrency_observed",
    ]
    return [field for field in fields if not _value_present(_profile_value(state, field))]


def _target_missing_fields(state: MigrationContextState) -> list[str]:
    fields = [
        "target_cloud",
        "target_runtime_preference",
        "target_storage_preference",
        "target_orchestrator_preference",
        "raw_retention_days",
        "curated_retention_days",
        "archive_retention_days",
        "purge_policy",
    ]
    context = state.analysis_package.target_context
    return [field for field in fields if not _value_present(context.get(field))]


def _readiness_status(state: MigrationContextState) -> tuple[str, str]:
    scale_missing = _scale_missing_fields(state)
    target_missing = _target_missing_fields(state)
    coverage = state.analysis_package.coverage_metrics or {}
    if coverage.get("meets_threshold") is False:
        return "Blocked", "Field-level coverage is below the required threshold."
    if scale_missing:
        return "Pending HITL", "Scale profile is incomplete for target sizing."
    if target_missing:
        return "Pending HITL", "Target platform or retention context is incomplete."
    if state.analysis_package.open_questions or state.technical_spec_draft.low_confidence_flags:
        return "Pending HITL", "Open questions or low-confidence items require approval."
    return "Ready for Agent 3", "No blocking handoff gaps detected by Agent 2."


def render_technical_spec(state: MigrationContextState, version: int) -> str:
    tsd = state.technical_spec_draft
    ap = state.analysis_package
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    parts: list[str] = []
    parts.append(f"# Technical Specification — {ap.pipeline_id}")
    parts.append("")
    parts.append(f"**Pipeline ID:** {ap.pipeline_id}  ")
    parts.append(f"**Spec Version:** v{version}  ")
    parts.append(f"**Generated:** {now} by {settings.agent_name} v{settings.agent_version}  ")
    parts.append(f"**Source Analysis Report:** {ap.report_id or 'n/a'}  ")
    parts.append("")
    parts.append("---")
    parts.append("")

    # 1. Pipeline overview
    parts.append("## 1. Pipeline Overview")
    parts.append("")
    eo = tsd.execution_order
    parts.append(f"- **Frequency:** {eo.frequency or 'unknown'}")
    parts.append(f"- **Avg runtime:** {eo.avg_runtime_minutes or 'n/a'} minutes")
    if ap.execution_metadata.p99_runtime_minutes is not None:
        parts.append(f"- **P99 runtime:** {ap.execution_metadata.p99_runtime_minutes} minutes")
    parts.append(f"- **SLA:** {eo.sla_minutes or 'n/a'} minutes")
    if ap.execution_metadata.concurrency_observed is not None:
        parts.append(f"- **Observed concurrency:** {ap.execution_metadata.concurrency_observed}")
    if ap.coverage_metrics:
        parts.append(
            "- **Field-level coverage:** "
            f"{ap.coverage_metrics.get('field_level_coverage_pct', 'n/a')}% "
            f"(threshold: {ap.coverage_metrics.get('threshold_pct', 'n/a')}%)"
        )
    parts.append("")

    # 1a. Source inventory
    parts.append("### 1.1 Source Inventory")
    parts.append("")
    src_rows = [
        [
            src.file_id,
            src.file_path,
            src.language,
            str(src.size_bytes or "_n/a_"),
            src.parser_used or "_n/a_",
        ]
        for src in ap.repository_manifest
    ]
    parts.append(_md_table(["File ID", "Path", "Language", "Size Bytes", "Parser"], src_rows))

    # 1b. Agent 3 readiness and HITL inputs
    parts.append("### 1.2 Agent 3 Readiness & HITL Inputs")
    parts.append("")
    readiness, reason = _readiness_status(state)
    scale_missing = _scale_missing_fields(state)
    target_missing = _target_missing_fields(state)
    readiness_rows = [
        ["Readiness status", readiness],
        ["Reason", reason],
        ["Safe for lineage/transformation analysis", "Yes"],
        ["Safe for target sizing", "Yes" if not scale_missing else "No - missing scale profile fields"],
        ["Safe for code generation", "Yes" if readiness == "Ready for Agent 3" else "No - requires HITL/orchestrator approval"],
        ["Missing scale fields", ", ".join(scale_missing) if scale_missing else "_none_"],
        ["Missing target/retention fields", ", ".join(target_missing) if target_missing else "_none_"],
        ["Open questions", str(len(ap.open_questions))],
        ["Low-confidence technical flags", str(len(tsd.low_confidence_flags))],
    ]
    parts.append(_md_table(["Signal", "Value"], readiness_rows))

    hitl_rows = [
        [q.question_id, q.description]
        for q in ap.open_questions
        if getattr(q, "question_id", "").startswith(("oq_operational_", "oq_target_"))
    ]
    if hitl_rows:
        parts.append("### 1.3 Required HITL Inputs Before Forward Engineering")
        parts.append("")
        parts.append(_md_table(["Question ID", "Required Input"], hitl_rows))

    # 2. Execution order
    parts.append("## 2. Execution Order & Dependencies")
    parts.append("")
    steps_by_id = {s.step_id: s for s in ap.transformation_metadata}
    src_map = _source_file_map(state)
    rows = []
    for i, step_id in enumerate(eo.order):
        step = steps_by_id.get(step_id)
        rows.append(
            [
                str(i + 1),
                step_id,
                step.segment_id if step else "_n/a_",
                step.operation_type if step else "_n/a_",
                src_map.get(step.source_file_id, step.source_file_id or "_n/a_") if step else "_n/a_",
                _join(step.source_tables) if step else "_n/a_",
                _join(step.target_tables) if step else "_n/a_",
            ]
        )
    parts.append(_md_table(["Order", "Step ID", "Segment", "Operation", "Source File", "Inputs", "Outputs"], rows))

    # 3. Schema definitions
    parts.append("## 3. Schema Definitions")
    parts.append("")
    for sd in tsd.schema_definitions:
        parts.append(f"### {sd.table}")
        parts.append("")
        parts.append(f"- Key columns: {_join(sd.key_columns)}")
        parts.append(f"- PII columns: {_join(sd.pii_columns)}")
        if sd.columns:
            parts.append(f"- Columns captured: {len(sd.columns)}")
        elif any(s.table == sd.table and s.column_count for s in ap.schema_catalog):
            source_schema = next(s for s in ap.schema_catalog if s.table == sd.table)
            parts.append(f"- Column count from Agent 1: {source_schema.column_count}")
        if sd.row_count_estimate:
            parts.append(f"- Row estimate: {sd.row_count_estimate:,}")
        if sd.row_count_peak:
            parts.append(f"- Peak rows: {sd.row_count_peak:,}")
        parts.append("")

    # 4. Lineage
    if _uses_lineage_fallback(state):
        parts.append("## 4. Table-Level Lineage Fallback")
    else:
        parts.append("## 4. Column-Level Lineage")
    parts.append("")
    lineage_rows = [
        [
            r.target_table,
            r.target_column,
            _join(r.source_tables),
            _join(r.source_columns),
            r.transformation or "_direct_",
            r.via_step or "_n/a_",
        ]
        for r in tsd.lineage
    ]
    parts.append(
        _md_table(
            ["Target Table", "Target Column", "Source Tables", "Source Columns", "Transformation", "Via Step"],
            lineage_rows,
        )
    )
    if _uses_lineage_fallback(state):
        parts.append(
            "> Lineage granularity note: Agent 1 did not provide explicit column_lineage for every mapping, "
            "so Agent 2 rendered table-level fallback rows with wildcard columns. Treat this as a handoff risk for code generation."
        )
        parts.append("")

    # 4a. Transformation metadata
    parts.append("### 4.1 Transformation Step Catalog")
    parts.append("")
    step_rows = []
    for step in ap.transformation_metadata:
        ev = step.evidence
        step_rows.append(
            [
                step.step_id,
                step.operation_type,
                _join(step.filter_predicates),
                _join(step.join_conditions),
                _join(step.aggregations),
                ev.confidence if ev and ev.confidence else "_n/a_",
                ev.source_ref if ev and ev.source_ref else "_n/a_",
            ]
        )
    parts.append(_md_table(["Step", "Operation", "Filters", "Joins", "Aggregations", "Confidence", "Evidence"], step_rows))

    # 5. Transformation pseudocode
    parts.append("## 5. Transformation Logic (Pseudocode)")
    parts.append("")
    for block in tsd.pseudocode:
        parts.append(f"### {block.step_id}")
        parts.append("")
        parts.append(f"```{block.language}")
        parts.append(block.code)
        parts.append("```")
        if block.notes:
            parts.append(f"_Notes: {block.notes}_")
        if block.confidence:
            parts.append(f"_Confidence: {block.confidence}_")
        parts.append("")

    # 6. Error handling
    parts.append("## 6. Error Handling Patterns")
    parts.append("")
    err_rows = [
        [p.location, p.pattern_id, p.behaviour, p.risk or "_n/a_"]
        for p in tsd.error_patterns
    ]
    parts.append(_md_table(["Location", "Pattern ID", "Behaviour", "Risk"], err_rows))

    # 7. DQ issues
    parts.append("## 7. Known Data Quality Issues")
    parts.append("")
    dq_rows = [
        [i.issue_id, i.severity, i.location or "_n/a_", i.description, i.recommendation or "_n/a_"]
        for i in tsd.dq_issues
    ]
    parts.append(_md_table(["ID", "Severity", "Location", "Description", "Recommendation"], dq_rows))

    # 7a. Anti-patterns
    parts.append("### 7.1 Legacy Anti-Patterns and Target Design Implications")
    parts.append("")
    anti_rows = []
    for item in ap.anti_patterns_summary.get("details", []):
        pattern = item.get("pattern", "_unknown_")
        note = item.get("note") or item.get("description") or "_n/a_"
        implication = {
            "row_by_row_iteration": "Redesign as Spark DataFrame/window operations; do not preserve row loop.",
            "silent_null_drop": "Make null handling explicit with DQ assertions and reject/quarantine policy.",
            "dynamic_sql": "Resolve runtime formulas before code generation or externalise as governed rules.",
            "hardcoded_monthly_partition": "Reassess partition strategy for target warehouse/object-store layout.",
            "broad_except": "Map to explicit retry/failure handling and observable task alerts.",
        }.get(pattern, "Review before selecting target implementation pattern.")
        anti_rows.append([
            pattern,
            item.get("location", "_n/a_"),
            item.get("severity", "_n/a_"),
            note,
            implication,
        ])
    parts.append(_md_table(["Pattern", "Location", "Severity", "Evidence", "Agent 3 Design Implication"], anti_rows))

    # 8. Confidence summary
    parts.append("## 8. Confidence Summary")
    parts.append("")
    lc_rows = [
        [f.element_id, f.category, f"{f.score:.2f}", f.note or ""]
        for f in tsd.low_confidence_flags
    ]
    parts.append(_md_table(["Element", "Category", "Score", "Note"], lc_rows))

    # 9. Traceability matrix
    parts.append("## 9. Traceability Matrix")
    parts.append("")
    trace_rows, hidden_count = traceability_markdown_rows(state, "technical_spec")
    parts.append(
        _md_table(
            ["Generated Section", "Generated Item", "Triggered By Agent 1 Input", "Source Reference", "Confidence"],
            trace_rows,
        )
    )
    if hidden_count:
        parts.append(
            f"_Traceability note: {hidden_count} additional technical traceability rows are available in metadata_sidecar.json._"
        )
        parts.append("")

    parts.append("## 10. Agent 3 Handoff Notes")
    parts.append("")
    handoff_rows = [
        [
            "Scale profile",
            (
                "Scale profile is complete enough for initial target sizing."
                if not _scale_missing_fields(state)
                else "Scale profile is incomplete; HITL/orchestrator must provide row volume, runtime, SLA, frequency, and concurrency before Agent 3 target sizing."
            ),
        ],
        [
            "Target context",
            (
                "Target platform and retention context are available."
                if not _target_missing_fields(state)
                else "Target platform and/or retention policy are incomplete; HITL should confirm these before future-state architecture."
            ),
        ],
        ["PII/security", "Tables with PII columns must drive masking, IAM, and governance choices."],
        ["Redesign candidates", "High/Medium anti-patterns should be redesigned, not directly translated."],
        _lineage_handoff_note(state),
        ["HITL dependency", "Open questions and low-confidence items must be cleared by the orchestrator before forward engineering."],
    ]
    parts.append(_md_table(["Topic", "Instruction"], handoff_rows))

    return "\n".join(parts) + "\n"
