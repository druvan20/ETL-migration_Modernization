# filename: nodes/llm_payloads.py

"""Small, bounded payload builders for LLM prompt inputs.

Agent 1 reports can contain thousands of semantic findings or business rules.
These helpers keep prompts focused on representative, high-signal metadata
while the complete source package remains available to deterministic renderers
and the metadata sidecar.
"""
from __future__ import annotations

from typing import Any

from ..schemas.migration_context import MigrationContextState

MAX_SCHEMA_TABLES = 40
MAX_COLUMNS_PER_TABLE = 20
MAX_TRANSFORMATION_STEPS = 80
MAX_BUSINESS_RULES = 80
MAX_SEMANTIC_ITEMS = 80
MAX_CONFIDENCE_ITEMS = 120
MAX_STRING_CHARS = 1200


def _short_text(value: Any, max_chars: int = MAX_STRING_CHARS) -> Any:
    if not isinstance(value, str):
        return value
    if len(value) <= max_chars:
        return value
    return value[:max_chars].rstrip() + "... [truncated]"


def _compact_value(value: Any, max_items: int = MAX_SEMANTIC_ITEMS) -> Any:
    if isinstance(value, dict):
        return {
            str(k): _compact_value(v, max_items=max_items)
            for k, v in list(value.items())[:max_items]
        }
    if isinstance(value, list):
        compacted = [_compact_value(v, max_items=max_items) for v in value[:max_items]]
        if len(value) > max_items:
            compacted.append({"truncated_count": len(value) - max_items})
        return compacted
    return _short_text(value)


def compact_schema_catalog(state: MigrationContextState) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for entry in state.analysis_package.schema_catalog[:MAX_SCHEMA_TABLES]:
        data = entry.model_dump()
        data["columns"] = data.get("columns", [])[:MAX_COLUMNS_PER_TABLE]
        if entry.columns and len(entry.columns) > MAX_COLUMNS_PER_TABLE:
            data["columns_truncated_count"] = len(entry.columns) - MAX_COLUMNS_PER_TABLE
        out.append(data)
    return out


def compact_transformations(state: MigrationContextState) -> list[dict[str, Any]]:
    return [
        step.model_dump()
        for step in state.analysis_package.transformation_metadata[:MAX_TRANSFORMATION_STEPS]
    ]


def compact_business_rules(state: MigrationContextState) -> list[dict[str, Any]]:
    rules = list(state.analysis_package.business_rules)
    rules.sort(
        key=lambda r: (
            not r.flagged_for_review,
            {"Low": 0, "Medium": 1, "High": 2}.get(str(r.confidence), 1),
            r.rule_id,
        )
    )
    return [rule.model_dump() for rule in rules[:MAX_BUSINESS_RULES]]


def compact_semantic_findings(state: MigrationContextState) -> dict[str, Any]:
    findings = state.analysis_package.semantic_findings or {}
    return {
        "summary": _compact_value(findings, max_items=MAX_SEMANTIC_ITEMS),
        "coverage_metrics": state.analysis_package.coverage_metrics,
        "anti_patterns_summary": state.analysis_package.anti_patterns_summary,
        "omission_note": (
            "Prompt payload is compacted for LLM context safety; complete "
            "semantic findings remain in the AnalysisPackage/sidecar path."
        ),
    }


def compact_confidence_scores(state: MigrationContextState) -> list[dict[str, Any]]:
    scores = state.analysis_package.confidence_scores
    if isinstance(scores, dict):
        return [_compact_value(scores)]
    return [_compact_value(score) for score in scores[:MAX_CONFIDENCE_ITEMS]]


def compact_technical_spec_draft(state: MigrationContextState) -> dict[str, Any]:
    draft = state.technical_spec_draft.model_dump()
    draft["schema_definitions"] = [
        {
            **schema,
            "columns": schema.get("columns", [])[:MAX_COLUMNS_PER_TABLE],
        }
        for schema in draft.get("schema_definitions", [])[:MAX_SCHEMA_TABLES]
    ]
    draft["lineage"] = draft.get("lineage", [])[:MAX_SEMANTIC_ITEMS]
    draft["pseudocode"] = draft.get("pseudocode", [])[:MAX_TRANSFORMATION_STEPS]
    draft["dq_issues"] = draft.get("dq_issues", [])[:MAX_SEMANTIC_ITEMS]
    draft["error_patterns"] = draft.get("error_patterns", [])[:MAX_SEMANTIC_ITEMS]
    draft["payload_note"] = "Compacted for LLM context safety."
    return draft
