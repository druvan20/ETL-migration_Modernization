# filename: rendering/func_spec_renderer.py

"""Render the Functional Specification draft into Markdown."""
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


def _safe_constraint_note(description: str, note: str | None) -> str:
    text = description.lower()
    if "pii" in text or "customer_email" in text or "customer_phone" in text:
        return (
            "Preserve the business meaning of these fields, but classify them as PII "
            "and apply masking, tokenisation, access controls, and audit policy in the target platform."
        )
    if "undocumented" in text or "flagged" in text:
        return (
            "Legacy behaviour is documented for review; do not finalise target behaviour "
            "until the orchestrator HITL gate resolves this item."
        )
    return note or "_n/a_"


def _constraint_rule_id(constraint_id: str, index: int, explicit: str | None) -> str:
    if explicit:
        return explicit
    if constraint_id.upper().startswith("BC-"):
        return f"br_{index:03d}"
    return "_unknown_"


def _compliance_context(state: MigrationContextState) -> str:
    if any(s.pii_columns for s in state.analysis_package.schema_catalog):
        return "PII present; specific regulatory regimes were not supplied by Agent 1."
    return "_none supplied by Agent 1_"


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return "_None_\n"
    sep = "|".join(["---"] * len(headers))
    body = "\n".join("| " + " | ".join(_cell(c) for c in r) + " |" for r in rows)
    return f"| {' | '.join(headers)} |\n|{sep}|\n{body}\n"


def _criterion_label(index: int, criterion_id: str | None) -> str:
    return criterion_id or f"SC-{index:03d}"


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


def _business_readiness_status(state: MigrationContextState) -> tuple[str, str]:
    if (state.analysis_package.coverage_metrics or {}).get("meets_threshold") is False:
        return "Blocked", "Field-level extraction coverage is below the required threshold."
    if _scale_missing_fields(state):
        return "Pending HITL", "Operational scale details are missing for target sizing."
    if _target_missing_fields(state):
        return "Pending HITL", "Target platform or retention policy needs stakeholder confirmation."
    if state.analysis_package.open_questions or state.technical_spec_draft.low_confidence_flags:
        return "Pending HITL", "Stakeholder review is needed for open or low-confidence items."
    return "Ready for downstream business analysis", "No blocking business handoff gaps detected by Agent 2."


def render_functional_spec(state: MigrationContextState, version: int) -> str:
    fsd = state.functional_spec_draft
    ap = state.analysis_package
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    parts: list[str] = []

    parts.append(f"# Functional Specification — {ap.pipeline_id}")
    parts.append("")
    parts.append(f"**Pipeline ID:** {ap.pipeline_id}  ")
    parts.append(f"**Spec Version:** v{version}  ")
    parts.append(f"**Generated:** {now} by {settings.agent_name} v{settings.agent_version}  ")
    parts.append("**Audience:** Business stakeholders, product owners, data governance")
    parts.append("")
    parts.append("---")
    parts.append("")

    # 1. Business Purpose
    parts.append("## 1. Business Purpose")
    parts.append("")
    if fsd.executive_summary:
        parts.append(f"**Pipeline name:** {fsd.executive_summary.pipeline_name}")
        parts.append("")
        parts.append(fsd.executive_summary.business_purpose)
        parts.append("")
        parts.append(fsd.executive_summary.summary)
        if fsd.executive_summary.primary_consumers:
            parts.append("")
            parts.append(
                f"Primary consumers (LLM-inferred): {_join(fsd.executive_summary.primary_consumers)}."
            )
    else:
        parts.append("_Executive summary not generated._")
    parts.append("")

    # 1a. Operating profile
    parts.append("### 1.1 Operating Profile")
    parts.append("")
    exec_meta = ap.execution_metadata
    profile_rows = [
        ["Schedule", exec_meta.frequency or "_unknown_"],
        ["Average runtime", f"{exec_meta.avg_runtime_minutes or '_unknown_'} minutes"],
        ["P99 runtime", f"{exec_meta.p99_runtime_minutes or '_unknown_'} minutes"],
        ["SLA", f"{exec_meta.sla_minutes or '_unknown_'} minutes"],
        ["Observed concurrency", str(exec_meta.concurrency_observed or "_unknown_")],
    ]
    if ap.coverage_metrics:
        profile_rows.append([
            "Field-level coverage",
            f"{ap.coverage_metrics.get('field_level_coverage_pct', 'n/a')}%",
        ])
    parts.append(_md_table(["Measure", "Value"], profile_rows))

    parts.append("### 1.2 Business Readiness Summary")
    parts.append("")
    readiness, reason = _business_readiness_status(state)
    scale_missing = _scale_missing_fields(state)
    target_missing = _target_missing_fields(state)
    readiness_rows = [
        ["Readiness status", readiness],
        ["Reason", reason],
        ["Business analysis can use lineage and transformation narrative", "Yes"],
        ["Target sizing can proceed", "Yes" if not scale_missing else "No - operational scale details are missing"],
        ["Architecture/code generation can proceed", "Yes" if readiness.startswith("Ready") else "No - approval or enrichment required"],
        ["Missing operational inputs", ", ".join(scale_missing) if scale_missing else "_none_"],
        ["Missing target/retention inputs", ", ".join(target_missing) if target_missing else "_none_"],
    ]
    parts.append(_md_table(["Signal", "Detail"], readiness_rows))

    if ap.stakeholders:
        parts.append("### 1.3 Stakeholders")
        parts.append("")
        stakeholder_rows = [
            [
                s.role,
                s.name_or_team,
                s.responsibility or "_n/a_",
            ]
            for s in ap.stakeholders
        ]
        parts.append(_md_table(["Role", "Name / Team", "Responsibility"], stakeholder_rows))

    if ap.kpis:
        parts.append("### 1.4 Key Performance Indicators")
        parts.append("")
        kpi_rows = [
            [
                k.name,
                k.definition,
                k.consumed_by or "_n/a_",
            ]
            for k in ap.kpis
        ]
        parts.append(_md_table(["KPI", "Definition", "Consumed By"], kpi_rows))

    if ap.operational_requirements:
        parts.append("### 1.5 Operational Requirements")
        parts.append("")
        ops_rows = [
            [
                item.requirement,
                item.target,
                item.current_performance or "_n/a_",
            ]
            for item in ap.operational_requirements
        ]
        parts.append(_md_table(["Requirement", "Target", "Current Performance"], ops_rows))

    # 2. Data Flow Narrative
    parts.append("## 2. Data Flow Narrative")
    parts.append("")
    if fsd.data_flow_narrative:
        parts.append(fsd.data_flow_narrative.narrative)
        parts.append("")
        for i, step in enumerate(fsd.data_flow_narrative.steps, start=1):
            parts.append(f"{i}. {step}")
    else:
        parts.append("_Narrative not generated._")
    parts.append("")

    # 3. Diagrams
    parts.append("## 3. Data Flow Diagrams")
    parts.append("")
    for diagram in fsd.diagrams:
        parts.append(f"### {diagram.diagram_type.title()} Diagram")
        parts.append("")
        parts.append("```mermaid")
        parts.append(diagram.mermaid_source)
        parts.append("```")
        parts.append("")

    # 4. Glossary
    parts.append("## 4. Glossary of Business Terms")
    parts.append("")
    g_rows = [
        [g.term, g.definition, _join(g.related_columns)]
        for g in fsd.glossary
    ]
    parts.append(_md_table(["Term", "Definition", "Related Columns"], g_rows))

    # 5. Business Constraints
    parts.append("## 5. Business Constraints")
    parts.append("")
    c_rows = []
    for i, c in enumerate(fsd.constraints, start=1):
        rule_id = _constraint_rule_id(c.constraint_id, i, c.business_rule_id)
        c_rows.append(
            [
                c.constraint_id,
                rule_id,
                c.description,
                c.origin_source_ref or c.origin or "_n/a_",
                c.priority,
                c.evidence_status,
                _safe_constraint_note(c.description, c.migration_note),
            ]
        )
    parts.append(
        _md_table(
            ["ID", "Rule ID", "Description", "Evidence", "Priority", "Evidence Status", "Migration Note"],
            c_rows,
        )
    )

    parts.append("### 5.1 Governance and Review Flags")
    parts.append("")
    pii_tables = [
        f"{s.table} ({_join(s.pii_columns)})"
        for s in ap.schema_catalog
        if s.pii_columns
    ]
    flag_rows = [
        ["PII propagation", "; ".join(pii_tables) if pii_tables else "_none detected_"],
        ["Flagged business rules", str(sum(1 for r in ap.business_rules if r.flagged_for_review))],
        ["Low-confidence business-review items", str(len(state.technical_spec_draft.low_confidence_flags))],
        ["Open questions", str(len(ap.open_questions))],
        ["Scale profile status", "Complete" if not _scale_missing_fields(state) else "Incomplete - HITL required"],
        ["Target context status", "Complete" if not _target_missing_fields(state) else "Incomplete - HITL required"],
    ]
    parts.append(_md_table(["Signal", "Detail"], flag_rows))

    # 6. DQ Risks
    parts.append("## 6. Data Quality Risks (Business View)")
    parts.append("")
    if fsd.dq_risk_summary:
        parts.append(fsd.dq_risk_summary.narrative)
        parts.append("")
        for r in fsd.dq_risk_summary.risks:
            parts.append(f"- {r}")
    else:
        parts.append("_No DQ risks summarised._")
    parts.append("")

    parts.append("### 6.1 Migration-Relevant Risk Register")
    parts.append("")
    risk_rows = []
    for item in ap.anti_patterns_summary.get("details", []):
        pattern = item.get("pattern", "_unknown_")
        business_impact = {
            "row_by_row_iteration": "Runtime and cost risk at high transaction volumes.",
            "silent_null_drop": "Possible under-reporting or customer-segment bias.",
            "dynamic_sql": "Rules may be incomplete until SME confirms runtime branches.",
            "hardcoded_monthly_partition": "Target storage layout may not meet scale or query needs.",
            "broad_except": "Operational failures may be hidden from support teams.",
        }.get(pattern, "Requires review before migration design is finalised.")
        risk_rows.append([
            pattern,
            item.get("location", "_n/a_"),
            item.get("severity", "_n/a_"),
            business_impact,
        ])
    parts.append(_md_table(["Risk", "Location", "Severity", "Business Impact"], risk_rows))


    # 7. Ownership
    parts.append("## 7. Ownership & Compliance Context")
    parts.append("")
    if fsd.ownership:
        parts.append(f"- **Domain:** {fsd.ownership.domain or '_unknown_'}")
        parts.append(f"- **Inferred owner:** {fsd.ownership.inferred_owner or '_unknown_'}")
        parts.append(f"- **Consumers (LLM-inferred):** {_join(fsd.ownership.consumers) if fsd.ownership.consumers else '_unknown_'}")
        parts.append(f"- **Compliance:** {_compliance_context(state)}")
    else:
        parts.append("_Ownership not inferred._")
    parts.append("")

    if ap.compliance_context:
        parts.append("### 7.1 Regulatory and Compliance Details")
        parts.append("")
        compliance_rows = [
            [
                item.regulation,
                item.description,
                item.status or "_n/a_",
                item.owner or "_n/a_",
            ]
            for item in ap.compliance_context
        ]
        parts.append(_md_table(["Regulation", "Description", "Status", "Owner"], compliance_rows))

    # 8. Open Questions
    parts.append("## 8. Open Questions for Stakeholder Review")
    parts.append("")
    if ap.open_questions:
        for q in ap.open_questions:
            parts.append(f"- **{q.question_id}**: {q.description}")
    else:
        parts.append("_No open questions raised by Agent 1._")
    parts.append("")

    if ap.migration_success_criteria:
        parts.append("## 9. Migration Success Criteria")
        parts.append("")
        success_rows = [
            [
                _criterion_label(i, item.criterion_id),
                item.description,
                item.validation_method or "_n/a_",
                item.owner or "_n/a_",
            ]
            for i, item in enumerate(ap.migration_success_criteria, start=1)
        ]
        parts.append(
            _md_table(
                ["ID", "Criterion", "Validation Method", "Owner"],
                success_rows,
            )
        )
        guidance_section = "## 10. Agent 3 Consumption Guidance"
        traceability_section = "## 11. Traceability Matrix"
    else:
        guidance_section = "## 9. Agent 3 Consumption Guidance"
        traceability_section = "## 10. Traceability Matrix"

    parts.append(guidance_section)
    parts.append("")
    guidance_rows = [
        [
            "Target sizing",
            (
                "Use operating profile, row estimates, peak rows, and SLA to select processing and storage tiers."
                if not _scale_missing_fields(state)
                else "Do not finalise sizing until HITL supplies missing operational volume, runtime, SLA, frequency, and concurrency inputs."
            ),
        ],
        [
            "Target platform",
            (
                "Use confirmed target cloud, runtime, storage, orchestration, and retention choices."
                if not _target_missing_fields(state)
                else "Confirm target platform and retention choices through HITL before future-state design."
            ),
        ],
        ["Pattern mapping", "Treat operation types and anti-patterns as target-design drivers, not just documentation notes."],
        ["Security", "Use PII propagation and compliance context when selecting masking, IAM, and governance controls."],
        ["Approval dependency", "Proceed only after the downstream orchestrator records HITL approval for open questions and low-confidence items."],
    ]
    parts.append(_md_table(["Area", "Guidance"], guidance_rows))

    parts.append(traceability_section)
    parts.append("")
    trace_rows, hidden_count = traceability_markdown_rows(state, "functional_spec")
    parts.append(
        _md_table(
            ["Generated Section", "Generated Item", "Triggered By Agent 1 Input", "Source Reference", "Confidence"],
            trace_rows,
        )
    )
    if hidden_count:
        parts.append(
            f"_Traceability note: {hidden_count} additional functional traceability rows are available in metadata_sidecar.json._"
        )
        parts.append("")

    return "\n".join(parts) + "\n"
