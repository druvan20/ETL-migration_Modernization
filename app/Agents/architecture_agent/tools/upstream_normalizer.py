"""Normalize Agent 1-3 artifacts into Agent 4's canonical input contract."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict_rows(value: Any) -> list[dict[str, Any]]:
    return [item for item in _as_list(value) if isinstance(item, dict)]


def _first_list(*values: Any) -> list[Any]:
    for value in values:
        if isinstance(value, list) and value:
            return value
    return []


def _merge_rows(*collections: Iterable[Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for collection in collections:
        for item in collection:
            if not isinstance(item, dict):
                continue
            key = repr(sorted(item.items()))
            if key in seen:
                continue
            seen.add(key)
            rows.append(item)
    return rows


def _target_options_ranked(future_state_brief: dict[str, Any]) -> Any:
    options = future_state_brief.get("target_options_ranked")
    if isinstance(options, dict):
        return (
            options.get("options")
            or options.get("ranked_options")
            or options.get("candidates")
            or options
        )
    return options or future_state_brief.get("ranked_options")


def normalize_upstream_artifacts(
    analysis_report: dict[str, Any],
    technical_spec: dict[str, Any],
    functional_spec: dict[str, Any],
    future_state_brief: dict[str, Any],
) -> dict[str, Any]:
    """Return the canonical Agent 4 evidence view.

    Upstream agents have emitted both flattened and nested contracts over time.
    This function intentionally preserves the canonical names Agent 4 expects
    while copying evidence from known alternate paths.
    """

    analysis_report = _as_dict(analysis_report)
    technical_spec = _as_dict(technical_spec)
    functional_spec = _as_dict(functional_spec)
    future_state_brief = _as_dict(future_state_brief)
    nested_technical = _as_dict(technical_spec.get("technical_spec"))
    nested_functional = _as_dict(functional_spec.get("functional_spec"))

    traceability_matrix = _merge_rows(
        _dict_rows(technical_spec.get("traceability_matrix")),
        _dict_rows(functional_spec.get("traceability_matrix")),
    )
    transformation_steps = _first_list(
        technical_spec.get("transformation_step_catalog"),
        nested_technical.get("transformation_step_catalog"),
        analysis_report.get("transformation_steps"),
        nested_technical.get("pseudocode"),
    )
    if not transformation_steps:
        transformation_steps = _merge_rows(
            _dict_rows(analysis_report.get("transformation_steps")),
            _dict_rows(nested_technical.get("pseudocode")),
        )

    business_rules = _first_list(
        functional_spec.get("business_rules"),
        nested_functional.get("business_rules"),
        analysis_report.get("business_rules"),
    )
    if isinstance(future_state_brief.get("business_rules"), dict):
        business_rules = _merge_rows(
            _dict_rows(business_rules),
            _dict_rows(future_state_brief["business_rules"].get("rules")),
        )

    source_inventory = _first_list(
        analysis_report.get("source_inventory"),
        technical_spec.get("source_inventory"),
        analysis_report.get("legacy_sources"),
    )

    canonical = {
        "schema_definitions": _first_list(
            technical_spec.get("schema_definitions"),
            nested_technical.get("schema_definitions"),
            analysis_report.get("schema_inventory"),
        ),
        "column_level_lineage": _first_list(
            technical_spec.get("column_level_lineage"),
            nested_technical.get("lineage"),
            analysis_report.get("column_lineage"),
            analysis_report.get("data_lineage"),
        ),
        "transformation_step_catalog": transformation_steps,
        "pseudocode_steps": _first_list(
            technical_spec.get("pseudocode_steps"),
            nested_technical.get("pseudocode"),
        ),
        "business_rules": business_rules,
        "business_constraints": _first_list(
            functional_spec.get("business_constraints"),
            nested_functional.get("constraints"),
        ),
        "traceability_matrix": traceability_matrix,
        "open_questions": _merge_rows(
            _dict_rows(analysis_report.get("open_questions")),
            _dict_rows(technical_spec.get("open_questions")),
            _dict_rows(functional_spec.get("open_questions")),
            _dict_rows(future_state_brief.get("open_questions_for_sme")),
        ),
        "source_inventory": source_inventory,
        "dq_issues": _first_list(
            technical_spec.get("known_data_quality_issues"),
            nested_technical.get("dq_issues"),
            analysis_report.get("dq_metadata"),
        ),
        "error_patterns": _first_list(
            technical_spec.get("error_patterns"),
            nested_technical.get("error_patterns"),
            analysis_report.get("error_handling_metadata"),
        ),
        "target_job_catalog": _first_list(
            technical_spec.get("target_job_catalog"),
            technical_spec.get("pipeline_technical_mapping"),
        ),
        "pipeline_technical_mapping": _first_list(
            technical_spec.get("pipeline_technical_mapping"),
            technical_spec.get("target_job_catalog"),
        ),
        "operational_profile": (
            technical_spec.get("operational_profile")
            or functional_spec.get("operational_profile")
            or analysis_report.get("operational_profile")
            or {}
        ),
        "target_context": (
            technical_spec.get("target_context")
            or functional_spec.get("target_context")
            or analysis_report.get("target_context")
            or {}
        ),
        "future_state_ranked_options": _target_options_ranked(future_state_brief),
        "future_state_selected_option": (
            future_state_brief.get("selected_option")
            or future_state_brief.get("selected_option_rank")
            or _as_dict(future_state_brief.get("governance_review")).get("selected_option")
        ),
        "future_state_pattern_classifications": (
            future_state_brief.get("pattern_classification")
            or future_state_brief.get("pattern_classifications")
            or {}
        ),
    }
    canonical["evidence_counts"] = {
        key: len(value)
        for key, value in canonical.items()
        if isinstance(value, list)
    }
    return canonical
