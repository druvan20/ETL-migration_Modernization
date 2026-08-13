"""Implementation-readiness controls for Agent 4 migration plans."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State
from app.Agents.architecture_agent.tools.fs_tools import write_artifact
from app.Agents.architecture_agent.tools.llm_client import invoke_llm
from app.Agents.architecture_agent.tools.llm_model_config import (
    get_llm_task_config,
    record_llm_task_config,
)
from app.Agents.architecture_agent.tools.llm_prompting import (
    build_prompt,
    clean_markdown_response,
    json_block,
    markdown_block,
)
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt

logger = get_logger(__name__)

TYPE_NOTE_RE = re.compile(r"Column datatype metadata indicates (?P<datatype>[^.]+)\.")
NULL_MARKER_RE = re.compile(r'null marker of "(?P<null_marker>[^"]*)"')
SKIP_RE = re.compile(r"skips (?P<skip_count>\d+) rows?")
PARSER_RE = re.compile(
    r'uses delimiter "(?P<delimiter>[^"]*)", quote character '
    r"(?P<quote>[^,]+), and row delimiter (?P<row_delimiter>[^.]+)\."
)


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _canonical(state: Agent4State) -> dict[str, Any]:
    canonical_inputs = state.get("canonical_inputs")
    return canonical_inputs if isinstance(canonical_inputs, dict) else {}


def _canonical_rows(state: Agent4State, key: str) -> list[dict[str, Any]]:
    return [row for row in _as_list(_canonical(state).get(key)) if isinstance(row, dict)]


def _technical_mapping(state: Agent4State) -> list[dict[str, Any]]:
    canonical_mapping = _canonical(state).get("pipeline_technical_mapping")
    if isinstance(canonical_mapping, dict):
        return _as_list(canonical_mapping.get("target_jobs"))
    if isinstance(canonical_mapping, list) and canonical_mapping:
        jobs: list[dict[str, Any]] = []
        for item in canonical_mapping:
            if not isinstance(item, dict):
                continue
            if "target_jobs" in item:
                jobs.extend(_as_list(item.get("target_jobs")))
            else:
                jobs.append(item)
        return [job for job in jobs if isinstance(job, dict)]

    technical_spec = state.get("technical_spec")
    if not isinstance(technical_spec, dict):
        return []
    mapping = technical_spec.get("pipeline_technical_mapping", [])
    if isinstance(mapping, dict):
        return _as_list(mapping.get("target_jobs"))
    jobs: list[dict[str, Any]] = []
    for pipeline_mapping in _as_list(mapping):
        jobs.extend(_as_list(pipeline_mapping.get("target_jobs")))
    return jobs


def _business_constraints(state: Agent4State) -> list[dict[str, Any]]:
    canonical_constraints = _canonical_rows(state, "business_constraints")
    if canonical_constraints:
        return canonical_constraints
    functional_spec = state.get("functional_spec")
    if not isinstance(functional_spec, dict):
        return []
    return [
        constraint
        for constraint in _as_list(functional_spec.get("business_constraints"))
        if isinstance(constraint, dict)
    ]


def _acceptance_criteria(state: Agent4State) -> list[str]:
    functional_spec = state.get("functional_spec")
    if not isinstance(functional_spec, dict):
        return []
    criteria = functional_spec.get("global_acceptance_criteria", [])
    return [str(item) for item in _as_list(criteria)]


def _dq_issues(state: Agent4State) -> list[dict[str, Any]]:
    canonical_issues = _canonical_rows(state, "dq_issues")
    if canonical_issues:
        return canonical_issues
    technical_spec = state.get("technical_spec")
    if not isinstance(technical_spec, dict):
        return []
    return [
        issue
        for issue in _as_list(technical_spec.get("known_data_quality_issues"))
        if isinstance(issue, dict)
    ]


def _transformation_steps(state: Agent4State) -> list[dict[str, Any]]:
    canonical_steps = _canonical_rows(state, "transformation_step_catalog")
    if canonical_steps:
        return canonical_steps
    technical_spec = state.get("technical_spec")
    if not isinstance(technical_spec, dict):
        return []
    return [
        step
        for step in _as_list(technical_spec.get("transformation_step_catalog"))
        if isinstance(step, dict)
    ]


def _lineage_rows(state: Agent4State) -> list[dict[str, Any]]:
    canonical_lineage = _canonical_rows(state, "column_level_lineage")
    if canonical_lineage:
        return canonical_lineage
    technical_spec = state.get("technical_spec")
    if not isinstance(technical_spec, dict):
        return []
    return [
        row
        for row in _as_list(technical_spec.get("column_level_lineage"))
        if isinstance(row, dict)
    ]


def _schema_rows(state: Agent4State) -> list[dict[str, Any]]:
    canonical_schema = _canonical_rows(state, "schema_definitions")
    if canonical_schema:
        return canonical_schema
    technical_spec = state.get("technical_spec")
    if not isinstance(technical_spec, dict):
        return []
    return [
        row
        for row in _as_list(technical_spec.get("schema_definitions"))
        if isinstance(row, dict)
    ]


def _dq_by_location(state: Agent4State) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for issue in _dq_issues(state):
        grouped.setdefault(str(issue.get("location", "unknown")), []).append(issue)
    return grouped


def _type_notes_by_location(state: Agent4State) -> dict[str, list[str]]:
    notes: dict[str, list[str]] = {}
    for issue in _dq_issues(state):
        match = TYPE_NOTE_RE.search(str(issue.get("description", "")))
        if not match:
            continue
        location = str(issue.get("location", "unknown"))
        datatype = match.group("datatype")
        notes.setdefault(location, []).append(datatype)
        base_location = location.split(".", 1)[0]
        if base_location != location:
            notes.setdefault(base_location, []).append(f"{location}: {datatype}")
    return notes


def _lineage_aliases(state: Agent4State, output_name: str) -> list[str]:
    aliases = {
        str(row.get("target_table"))
        for row in _lineage_rows(state)
        if str(row.get("target_table", "")).upper().startswith(output_name.upper())
        and str(row.get("target_table")) != output_name
    }
    return sorted(alias for alias in aliases if alias and alias != "None")


def _lineage_columns(state: Agent4State, output_name: str) -> list[str]:
    columns = {
        str(row.get("target_column"))
        for row in _lineage_rows(state)
        if str(row.get("target_table")) == output_name
        or str(row.get("target_table", "")).upper().startswith(output_name.upper())
    }
    return sorted(column for column in columns if column and column != "None")


def _schema_for_output(state: Agent4State, output_name: str) -> dict[str, Any]:
    for schema in _schema_rows(state):
        if str(schema.get("table")) == output_name:
            return schema
    return {}


def _relevant_steps(state: Agent4State, output_names: list[str]) -> list[dict[str, Any]]:
    output_text = " ".join(name.lower() for name in output_names)
    selected = []
    for step in _transformation_steps(state):
        step_text = " ".join(
            str(step.get(key, "")).lower()
            for key in (
                "operation",
                "operation_type",
                "joins",
                "join_conditions",
                "filters",
                "filter_predicates",
                "aggregations",
                "description",
                "pseudocode",
                "code",
            )
        )
        if any(token in step_text for token in ("join", "filter", "aggregation", "rank", "sort")):
            selected.append(step)
        elif output_text and any(name.lower() in step_text for name in output_names):
            selected.append(step)
    return (selected or _transformation_steps(state))[:20]


def _markdown_table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(value) for value in row) + " |")
    return lines


def _cell(value: Any) -> str:
    if value is None:
        return ""
    text = ", ".join(str(item) for item in value) if isinstance(value, list) else str(value)
    return text.replace("\n", " ").replace("|", "\\|")


def _slug(value: Any) -> str:
    text = re.sub(r"[^A-Za-z0-9]+", "_", str(value)).strip("_")
    return text.upper() or "UNKNOWN"


def _decision_register(state: Agent4State) -> list[list[str]]:
    rows: list[list[str]] = []
    for index, constraint in enumerate(_business_constraints(state), start=1):
        constraint_id = str(constraint.get("id") or f"BC-{index:03d}")
        rows.append(
            [
                f"HITL-{_slug(constraint_id)}",
                str(constraint.get("description") or constraint_id),
                "Business owner / data SME",
                "APPROVED_AS_SOURCE_BACKED, APPROVED_WITH_EXCEPTION, REDESIGN_REQUIRED, REJECTED",
                "ops.hitl_decisions",
                "Pre-implementation gate and P3 reconciliation sign-off",
            ]
        )

    operation_controls: dict[str, str] = {}
    for step in _transformation_steps(state):
        step_text = " ".join(
            str(step.get(key, ""))
            for key in ("operation", "joins", "filters", "aggregations")
        ).lower()
        if "join" in step_text:
            operation_controls["JOIN"] = "Join semantics, unmatched records, and cardinality"
        if "aggregation" in step_text or "sum(" in step_text or "max(" in step_text or "min(" in step_text:
            operation_controls["AGG"] = "Aggregation grain, null handling, and numeric tolerance"
        if "filter" in step_text or "router" in step_text or "route" in step_text:
            operation_controls["ROUTE"] = "Filter/router predicate boundaries and exception routing"
        if "rank" in step_text or "sort" in step_text:
            operation_controls["ORDER"] = "Sort/rank ordering, null ordering, and tie-breakers"

    for control_id, blocked_area in sorted(operation_controls.items()):
        rows.append(
            [
                f"HITL-{control_id}-001",
                blocked_area,
                "Data SME / downstream owner",
                "SOURCE_SEMANTICS_APPROVED, TARGET_RULE_APPROVED, REDESIGN_REQUIRED",
                "ops.hitl_decisions",
                "Transformation configuration and validation gate",
            ]
        )

    if _dq_issues(state):
        rows.append(
            [
                "HITL-DQ-001",
                "Data-quality thresholds and accepted reject volumes",
                "Data quality lead / data steward",
                "EXACT_MATCH, APPROVED_TOLERANCE, APPROVED_EXCEPTION, REJECTED",
                "ops.hitl_decisions",
                "Parser, schema, and reconciliation gates",
            ]
        )

    return rows or [
        [
            "HITL-MANUAL-001",
            "No structured business-rule decisions were available",
            "Migration owner",
            "APPROVED, REJECTED",
            "ops.hitl_decisions",
            "Manual readiness review",
        ]
    ]


def _validation_rows(state: Agent4State) -> list[list[str]]:
    rows: list[list[str]] = []
    for target_job in _technical_mapping(state):
        job_id = str(target_job.get("job_id") or "unknown")
        outputs = ", ".join(str(output) for output in _as_list(target_job.get("target_outputs")))
        comparison_key = "pipeline_id, workflow_id, run_id, batch_id"
        rows.append(
            [
                f"VAL-{_slug(job_id)}-ROW",
                f"Row-count and output reconciliation for `{job_id}`",
                comparison_key,
                "0 unexplained variance; threshold overrides require HITL_REQUIRED",
                "Block P3 signoff for affected output",
            ]
        )
        rows.append(
            [
                f"VAL-{_slug(job_id)}-BUS",
                f"Business-rule acceptance for {outputs or job_id}",
                comparison_key,
                "Must satisfy source-backed functional acceptance criteria or approved exception",
                "Business/data SME review",
            ]
        )

    step_kinds: dict[str, str] = {}
    for step in _transformation_steps(state):
        step_text = " ".join(
            str(step.get(key, ""))
            for key in ("operation", "joins", "filters", "aggregations")
        ).lower()
        if "join" in step_text:
            step_kinds["JOIN"] = "Matched, unmatched, duplicate, and cardinality metrics"
        if "aggregation" in step_text or "sum(" in step_text or "max(" in step_text or "min(" in step_text:
            step_kinds["AGG"] = "Aggregate totals, null counts, and precision checks"
        if "filter" in step_text or "router" in step_text or "route" in step_text:
            step_kinds["ROUTE"] = "Predicate/routing counts and exception route checks"
        if "rank" in step_text or "sort" in step_text:
            step_kinds["ORDER"] = "Deterministic ordering and repeatability checks"

    for kind, metric in sorted(step_kinds.items()):
        rows.append(
            [
                f"VAL-{kind}-001",
                metric,
                "workflow_id, transformation_step_id, run_id, batch_id",
                "Metric-specific tolerance HITL_REQUIRED where not source-backed",
                "Block affected workflow promotion",
            ]
        )

    if _dq_issues(state):
        rows.append(
            [
                "VAL-DQ-001",
                "Parser, schema, datatype, reject, and bad-record controls",
                "source_object, file_name, record_hash, exception_type, run_id",
                "Legacy parser behavior preserved or SME-approved exception recorded",
                "Return to P2",
            ]
        )

    return rows or [
        [
            "VAL-MANUAL-001",
            "Manual validation required because no structured target jobs were available",
            "pipeline_id, run_id",
            "HITL_REQUIRED",
            "Block handoff",
        ]
    ]


def _traceability_rows(state: Agent4State) -> list[list[str]]:
    rows = []
    for index, row in enumerate(_canonical_rows(state, "traceability_matrix")[:25], start=1):
        rows.append(
            [
                row.get("id") or row.get("trace_id") or f"TRACE-{index:03d}",
                row.get("rule_id") or row.get("source_id") or row.get("source") or "traceability",
                row.get("requirement") or row.get("description") or row.get("target") or "",
                row.get("evidence") or row.get("source_ref") or row.get("source_refs") or "source-backed row",
                row.get("priority") or row.get("confidence") or "unknown",
                "P1/P2/P3/P4 controls as applicable",
            ]
        )
    for constraint in _business_constraints(state):
        rows.append(
            [
                constraint.get("id", "unknown"),
                constraint.get("rule_id", "unknown"),
                constraint.get("description", ""),
                constraint.get("evidence", "not provided"),
                constraint.get("priority", "unknown"),
                "P1/P2/P3/P4 controls as applicable",
            ]
        )
    for issue in _dq_issues(state)[:12]:
        rows.append(
            [
                issue.get("id", "unknown"),
                "data_quality",
                f"{issue.get('location')}: {issue.get('description')}",
                issue.get("recommendation", "not provided"),
                issue.get("severity", "unknown"),
                "P1 parser setup, P2 implementation, P3 validation",
            ]
        )
    return rows


def _source_inventory_rows(state: Agent4State) -> list[list[str]]:
    rows = []
    for source in _canonical_rows(state, "source_inventory")[:25]:
        rows.append(
            [
                source.get("file_id") or source.get("id") or source.get("file_path") or "unknown",
                source.get("file_path") or source.get("path") or source.get("name") or "",
                source.get("language") or source.get("source_type") or "",
                source.get("parser_used") or source.get("parser") or "",
            ]
        )
    return rows


def _business_rule_rows(state: Agent4State) -> list[list[str]]:
    rows = []
    for index, rule in enumerate(_canonical_rows(state, "business_rules")[:25], start=1):
        rows.append(
            [
                rule.get("rule_id") or rule.get("id") or f"BR-{index:03d}",
                rule.get("name") or rule.get("description") or rule.get("rule") or "",
                rule.get("evidence") or rule.get("source_ref") or rule.get("source_refs") or "",
                rule.get("confidence") or rule.get("priority") or "",
            ]
        )
    return rows


def _business_constraint_rows(state: Agent4State) -> list[list[str]]:
    rows = []
    for index, constraint in enumerate(_business_constraints(state)[:25], start=1):
        rows.append(
            [
                constraint.get("id") or f"BC-{index:03d}",
                constraint.get("rule_id") or constraint.get("category") or "",
                constraint.get("description") or constraint.get("constraint") or "",
                constraint.get("evidence") or constraint.get("source_ref") or "",
                constraint.get("priority") or constraint.get("confidence") or "",
            ]
        )
    return rows


def _output_rows(state: Agent4State) -> list[list[Any]]:
    dq_by_location = _dq_by_location(state)
    type_notes = _type_notes_by_location(state)
    rows = []
    for target_job in _technical_mapping(state):
        outputs = [str(output) for output in _as_list(target_job.get("target_outputs"))]
        for output in outputs:
            schema = _schema_for_output(state, output)
            dq_ids = [str(issue.get("id")) for issue in dq_by_location.get(output, [])]
            aliases = _lineage_aliases(state, output)
            columns = _lineage_columns(state, output)
            rows.append(
                [
                    target_job.get("job_id", "unknown"),
                    output,
                    aliases or "none",
                    ", ".join(columns[:10]) or "lineage columns not captured",
                    schema.get("key_columns") or "not captured",
                    schema.get("pii_columns") or "use functional PII propagation",
                    type_notes.get(output, [])[:4] or "not captured",
                    dq_ids[:8] or "none",
                ]
            )
    return rows


def _backlog_rows(state: Agent4State) -> list[list[str]]:
    rows = []
    for target_job in _technical_mapping(state):
        job_id = str(target_job.get("job_id", "unknown"))
        outputs = ", ".join(str(output) for output in _as_list(target_job.get("target_outputs")))
        component = str(target_job.get("target_component", "target_component_unknown"))
        rows.extend(
            [
                [
                    f"A5-P2-{job_id.upper()}-001",
                    "P2",
                    job_id,
                    f"Implement target component `{component}` with source-to-target lineage.",
                    "technical_spec, functional_spec, future_state_brief",
                    outputs or component,
                    "Compile/parse target assets and emit audit metadata",
                ],
                [
                    f"A5-P3-{job_id.upper()}-001",
                    "P3",
                    job_id,
                    "Implement reconciliation checks for row counts, business rules, and exceptions.",
                    outputs or component,
                    "recon and exception tables",
                    "Validation report passes approved thresholds",
                ],
            ]
        )
    return rows


def _ingestion_control_rows(state: Agent4State) -> list[list[str]]:
    rows = []
    keywords = ("null marker", "delimiter", "quote", "skip", "bad")
    for issue in _dq_issues(state):
        description = str(issue.get("description", ""))
        if any(keyword in description.lower() for keyword in keywords):
            rows.append(
                [
                    issue.get("id", "unknown"),
                    issue.get("location", "unknown"),
                    description,
                    issue.get("recommendation", "not provided"),
                ]
            )
    return rows[:20]


def _parser_control_rows(state: Agent4State) -> list[list[str]]:
    controls: dict[str, dict[str, str]] = {}
    ids: dict[str, list[str]] = {}
    for issue in _dq_issues(state):
        issue_id = str(issue.get("id", "unknown"))
        location = str(issue.get("location") or "")
        description = str(issue.get("description") or "")
        if not location:
            continue

        null_match = NULL_MARKER_RE.search(description)
        skip_match = SKIP_RE.search(description)
        parser_match = PARSER_RE.search(description)
        if not (null_match or skip_match or parser_match):
            continue

        control = controls.setdefault(location, {})
        ids.setdefault(location, []).append(issue_id)
        if null_match:
            control["null_marker"] = null_match.group("null_marker")
        if skip_match:
            control["skip_count"] = skip_match.group("skip_count")
        if parser_match:
            control["delimiter"] = parser_match.group("delimiter")
            control["quote"] = parser_match.group("quote").strip()
            control["row_delimiter"] = parser_match.group("row_delimiter").strip()

    rows = []
    for location in sorted(controls):
        control = controls[location]
        rows.append(
            [
                location,
                ", ".join(ids.get(location, [])),
                control.get("null_marker", "not captured"),
                control.get("skip_count", "not captured"),
                control.get("delimiter", "not captured"),
                control.get("quote", "not captured"),
                control.get("row_delimiter", "not captured"),
            ]
        )
    return rows


def _datatype_control_rows(state: Agent4State) -> list[list[str]]:
    rows = []
    for issue in _dq_issues(state):
        issue_id = str(issue.get("id", "unknown"))
        description = str(issue.get("description") or "")
        match = TYPE_NOTE_RE.search(description)
        if not match:
            continue
        rows.append(
            [
                issue_id,
                str(issue.get("location") or "unknown"),
                match.group("datatype").strip(),
                str(issue.get("recommendation") or "Map to an equivalent target type."),
            ]
        )
    return rows


def _deterministic_implementation_readiness(state: Agent4State) -> str:
    criteria = _acceptance_criteria(state)
    target_jobs = _technical_mapping(state)
    output_names = [
        str(output)
        for target_job in target_jobs
        for output in _as_list(target_job.get("target_outputs"))
    ]
    steps = _relevant_steps(state, output_names)

    lines = [
        "### Implementation Readiness Summary",
        "",
        (
            "This section converts the migration narrative into reviewable controls "
            "for Agent 5. Values marked `HITL_REQUIRED` must be approved before "
            "implementation or cutover promotion."
        ),
        "",
    ]

    evidence_counts = _canonical(state).get("evidence_counts", {})
    if isinstance(evidence_counts, dict) and evidence_counts:
        lines.extend(
            [
                "Canonical upstream evidence counts: "
                + ", ".join(
                    f"{key}={value}"
                    for key, value in sorted(evidence_counts.items())
                    if key
                    in {
                        "traceability_matrix",
                        "transformation_step_catalog",
                        "business_constraints",
                        "business_rules",
                        "schema_definitions",
                        "source_inventory",
                    }
                )
                + ".",
                "",
            ]
        )

    source_rows = _source_inventory_rows(state)
    if source_rows:
        lines.extend(["### Source Inventory Summary", ""])
        lines.extend(
            _markdown_table(
                ["Source ID", "Path", "Language/Type", "Parser"],
                source_rows,
            )
        )
        lines.append("")

    lines.extend(["### Source Traceability Matrix", ""])
    traceability_rows = _traceability_rows(state)
    if traceability_rows:
        lines.append(
            f"Traceability coverage includes {len(_canonical_rows(state, 'traceability_matrix'))} canonical upstream rows."
        )
        lines.append("")
        lines.extend(
            _markdown_table(
                ["Source ID", "Rule/Type", "Requirement", "Evidence/Recommendation", "Priority", "Plan Coverage"],
                traceability_rows,
            )
        )
    else:
        lines.append("- No structured traceability records were available; require manual review.")
    lines.append("")

    constraint_rows = _business_constraint_rows(state)
    if constraint_rows:
        lines.extend(["### Business Constraints", ""])
        lines.extend(
            _markdown_table(
                ["Constraint ID", "Rule/Category", "Constraint", "Evidence", "Priority"],
                constraint_rows,
            )
        )
        lines.append("")

    rule_rows = _business_rule_rows(state)
    if rule_rows:
        lines.extend(["### Business Rules", ""])
        lines.extend(
            _markdown_table(
                ["Rule ID", "Rule", "Evidence", "Confidence/Priority"],
                rule_rows,
            )
        )
        lines.append("")

    lines.extend(["### Output, Schema, And Naming Readiness", ""])
    output_rows = _output_rows(state)
    if output_rows:
        lines.extend(
            _markdown_table(
                [
                    "Workflow",
                    "Declared Output",
                    "Lineage Alias Drift",
                    "Lineage Columns",
                    "Key Columns",
                    "PII Columns",
                    "Datatype Notes",
                    "DQ IDs",
                ],
                output_rows,
            )
        )
    else:
        lines.append("- No target-output mapping was available; block Agent 5 handoff.")
    lines.append("")

    lines.extend(["### Transformation Evidence To Preserve", ""])
    if steps:
        lines.extend(
            _markdown_table(
                ["Step", "Operation", "Join", "Filter", "Aggregation", "Evidence", "Confidence"],
                [
                    [
                        step.get("step") or step.get("step_id") or step.get("id") or "unknown",
                        step.get("operation") or step.get("operation_type") or step.get("description") or "",
                        step.get("joins") or step.get("join_conditions") or "",
                        step.get("filters") or step.get("filter_predicates") or "",
                        step.get("aggregations", ""),
                        step.get("evidence", ""),
                        step.get("confidence", ""),
                    ]
                    for step in steps
                ],
            )
        )
    else:
        lines.append("- No transformation step catalog was available; require manual review.")
    lines.append("")

    lines.extend(["### HITL Decision Register", ""])
    lines.extend(
        _markdown_table(
            [
                "Decision ID",
                "Blocked Area",
                "Approver",
                "Allowed Values",
                "Storage",
                "Enforcement Point",
            ],
            _decision_register(state),
        )
    )
    lines.append("")

    lines.extend(["### Validation Acceptance Criteria", ""])
    lines.extend(
        _markdown_table(
            ["Check ID", "Metric", "Comparison Key", "Pass/Fail Rule", "Escalation"],
            _validation_rows(state),
        )
    )
    if criteria:
        lines.extend(["", "Functional acceptance criteria carried forward:"])
        lines.extend(f"- {criterion}" for criterion in criteria)
    lines.append("")

    lines.extend(["### Parser And Ingestion Controls", ""])
    parser_rows = _parser_control_rows(state)
    if parser_rows:
        lines.extend(
            _markdown_table(
                [
                    "Location",
                    "DQ IDs",
                    "Null Marker",
                    "Skip Count",
                    "Delimiter",
                    "Quote Character",
                    "Row Delimiter",
                ],
                parser_rows,
            )
        )
        lines.append("")

    ingestion_rows = _ingestion_control_rows(state)
    if ingestion_rows:
        lines.extend(
            _markdown_table(
                ["DQ ID", "Location", "Legacy Parser Behavior", "Target Requirement"],
                ingestion_rows,
            )
        )
    else:
        lines.append("- No parser controls were detected in the technical spec.")
    lines.append("")

    lines.extend(["### Source-Backed Datatype Controls", ""])
    datatype_rows = _datatype_control_rows(state)
    if datatype_rows:
        lines.extend(
            _markdown_table(
                ["DQ ID", "Location", "Legacy Datatype", "Target Mapping Requirement"],
                datatype_rows,
            )
        )
    else:
        lines.append("- No datatype controls were detected in the technical spec.")
    lines.append("")

    lines.extend(["### Agent 5 Backlog Seed", ""])
    backlog_rows = _backlog_rows(state)
    if backlog_rows:
        lines.extend(
            _markdown_table(
                ["Task ID", "Phase", "Workflow", "Implementation Action", "Inputs", "Outputs", "Verification"],
                backlog_rows,
            )
        )
    else:
        lines.append("- No Agent 5 backlog could be derived; block handoff.")
    lines.append("")

    return "\n".join(lines).strip() + "\n"


def _llm_implementation_readiness(
    state: Agent4State,
    seed_readiness_md: str,
) -> str:
    config = get_llm_task_config("implementation_readiness")
    prompt = build_prompt(
        load_prompt("implementation_readiness"),
        [
            markdown_block("Seed Readiness Fragment To Preserve And Enrich", seed_readiness_md),
            json_block("Migration Blueprint", state.get("blueprint")),
            json_block("Manifest", state.get("manifest")),
            json_block("Analyse Code Agent Output", state.get("analysis_report")),
            json_block("Technical Specification", state.get("technical_spec")),
            json_block("Functional Specification", state.get("functional_spec")),
            json_block("Future-State Design Brief", state.get("future_state_brief")),
            markdown_block("Phased Migration Plan", state.get("phased_plan_body_md", "")),
            markdown_block("Environment Topology", state.get("env_topology_md", "")),
            json_block(
                "Reviewer Feedback",
                state.get("section_feedback", {}).get("implementation_readiness"),
            ),
        ],
    )
    response = invoke_llm(
        prompt,
        trace_context=state.get("trace_context"),
        model=config.model,
        reasoning_effort=config.reasoning_effort,
        temperature=config.temperature,
    )
    additions = clean_markdown_response(str(response)).strip()
    return re.sub(
        r"^#{1,4}\s+LLM Architecture Additions\s*\n+",
        "",
        additions,
        count=1,
        flags=re.IGNORECASE,
    )


def generate_implementation_readiness(state: Agent4State) -> Agent4State:
    """Generate implementation-readiness controls for HITL and Agent 5."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "generate_implementation_readiness"}
    with log_context(run_id=run_id, node="generate_implementation_readiness"):
        logger.info("Starting generate_implementation_readiness node.", extra=log_extra)
        seed_readiness_md = _deterministic_implementation_readiness(state)
        if state.get("enable_llm_generation") is False:
            readiness_md = seed_readiness_md
            llm_used = False
        else:
            llm_additions_md = _llm_implementation_readiness(state, seed_readiness_md)
            readiness_md = (
                seed_readiness_md.rstrip()
                + "\n\n### LLM Architecture Additions\n\n"
                + llm_additions_md.strip()
                + "\n"
            )
            llm_used = True

        readiness_path = Path(state["artifact_dir"]) / "implementation_readiness_fragment.md"
        write_artifact(readiness_path, readiness_md)
        logger.info("Completed generate_implementation_readiness node.", extra=log_extra)
        return {
            "implementation_readiness_md": readiness_md,
            "implementation_readiness_fragment_path": str(readiness_path),
            "implementation_readiness_llm_used": llm_used,
            "llm_task_configs": record_llm_task_config(
                state,
                "implementation_readiness",
            ),
        }
