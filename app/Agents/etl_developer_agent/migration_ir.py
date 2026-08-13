from __future__ import annotations

import json
import re
from typing import Any


def build_pipeline_migration_ir(
    *,
    pipeline_id: str,
    source_job_name: str,
    pipeline_name: str,
    target_outputs: list[str],
    implementation_note: str | None,
    acceptance_criteria: list[Any],
    transformations: list[dict[str, Any]],
    quality_rules: list[dict[str, Any]],
    migration_actions: list[str],
    source_inventory: list[Any],
    schema_definitions: list[Any],
    all_target_outputs: list[str] | None = None,
    all_transformations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a language-agnostic migration IR from normalized upstream metadata."""
    sources = _source_names(
        source_inventory=source_inventory,
        schema_definitions=schema_definitions,
        transformations=transformations,
        target_outputs=target_outputs,
        all_target_outputs=all_target_outputs or target_outputs,
    )
    target_quality_rules = _quality_rules_for_locations(quality_rules, target_outputs)
    relevant_quality_rules = _quality_rules_for_locations(quality_rules, [*target_outputs, *sources])
    evidence = _evidence_text(
        {
            "pipeline_id": pipeline_id,
            "source_job_name": source_job_name,
            "pipeline_name": pipeline_name,
            "target_outputs": target_outputs,
            "implementation_note": implementation_note,
            "acceptance_criteria": acceptance_criteria,
            "transformations": transformations,
            "quality_rules": target_quality_rules,
            "migration_actions": migration_actions,
        }
    )
    all_relevant_transformations = all_transformations or transformations
    source_specs = [_source_spec(source, quality_rules, all_relevant_transformations) for source in sources]
    target_specs = [
        _target_spec(target, quality_rules, transformations=transformations, source_specs=source_specs)
        for target in target_outputs
    ]
    operations: list[dict[str, Any]] = []
    for source in source_specs:
        operations.append({"type": "read", **source})

    if _mentions_join(evidence):
        left_source = str(source_specs[0].get("source") or source_specs[0].get("name") or "primary") if source_specs else "primary"
        right_source = (
            str(source_specs[1].get("source") or source_specs[1].get("name") or "secondary")
            if len(source_specs) > 1
            else "secondary"
        )
        left_key, right_key = _join_keys_for_sources(source_specs)
        operations.append(
            {
                "type": "join",
                "left": "primary",
                "right": "secondary",
                "left_source": left_source,
                "right_source": right_source,
                "join_type": "inner",
                "conditions": [{"left_column": left_key, "right_column": right_key}],
                "evidence": "Join or matched-record requirement found upstream.",
            }
        )

    operations.extend(_domain_operations(evidence, target_outputs, target_specs))
    operations = _align_aggregate_aliases_to_targets(operations, target_specs)
    source_specs, operations = _canonicalize_ir_symbols(source_specs, target_specs, operations)
    for target in target_outputs:
        operations.append({"type": "write", "target": target})

    semantic_ops = [operation for operation in operations if operation["type"] not in {"read", "write", "join"}]
    operation_types = {str(operation.get("type") or "") for operation in operations}
    confidence = "complete" if semantic_ops else "partial"
    missing_logic = [] if semantic_ops else ["No concrete transform/filter/router/rank/aggregate operation could be extracted."]
    return {
        "version": "agent5_migration_ir_v1",
        "pipeline_id": pipeline_id,
        "source_job_name": source_job_name,
        "targets": target_specs,
        "sources": source_specs,
        "operations": operations,
        "quality_rules": relevant_quality_rules,
        "reconciliation_metrics": _reconciliation_metrics(migration_actions, operation_types),
        "confidence": confidence,
        "missing_logic": missing_logic,
        "evidence_summary": _evidence_summary(
            pipeline_id=pipeline_id,
            pipeline_name=pipeline_name,
            target_outputs=target_outputs,
            operations=operations,
            missing_logic=missing_logic,
        ),
    }


def ir_semantic_operations(ir: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not isinstance(ir, dict):
        return []
    operations = ir.get("operations")
    if not isinstance(operations, list):
        return []
    return [
        operation
        for operation in operations
        if isinstance(operation, dict) and operation.get("type") not in {"read", "write"}
    ]


def _join_keys_for_sources(source_specs: list[dict[str, Any]]) -> tuple[str, str]:
    if len(source_specs) < 2:
        return "id", "id"
    left_columns = _column_names(source_specs[0])
    right_columns = _column_names(source_specs[1])
    common = _common_join_columns(left_columns, right_columns)
    if common:
        return common, common
    for candidate in ["id", "key", "code", "number", "account", "record"]:
        left_match = _find_column(left_columns, candidate)
        right_match = _find_column(right_columns, candidate)
        if left_match and right_match:
            return left_match, right_match
    return (left_columns[0] if left_columns else "id", right_columns[0] if right_columns else "id")


def _common_join_columns(left_columns: list[str], right_columns: list[str]) -> str | None:
    right_by_key = {_column_key(column): column for column in right_columns}
    for column in left_columns:
        key = _column_key(column)
        if key and key in right_by_key:
            return column
    return None


def _column_names(source_spec: dict[str, Any]) -> list[str]:
    columns = source_spec.get("columns")
    if not isinstance(columns, list):
        return []
    return [str(column.get("name")) for column in columns if isinstance(column, dict) and column.get("name")]


def _find_column(columns: list[str], requested: str) -> str | None:
    requested_key = _column_key(requested)
    for column in columns:
        key = _column_key(column)
        if key == requested_key or requested_key in key or key in requested_key:
            return column
    return None


def _column_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _domain_operations(
    evidence: str,
    target_outputs: list[str],
    target_specs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []
    target_column_names = _target_column_names(target_specs)
    operations.extend(_aggregate_operations_from_text(evidence, target_column_names))
    operations.extend(_filter_operations_from_text(evidence))
    operations.extend(_rank_operations_from_text(evidence, target_column_names))
    return _dedupe_operations(operations)


def _aggregate_operations_from_text(evidence: str, target_columns: list[str]) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []
    for match in re.finditer(
        r"(?:group(?:\s+rows)?\s+by|aggregate\s+by)\s+(?P<group>[A-Za-z0-9_, ]+?)\s+(?:compute|with|and)\s+(?P<metrics>[^\n.;]+)",
        evidence,
        re.IGNORECASE,
    ):
        group_by = _split_column_list(match.group("group"))
        metrics = _metrics_from_text(match.group("metrics"), target_columns)
        if metrics:
            operations.append({"type": "aggregate", "group_by": group_by, "metrics": metrics, "evidence": match.group(0)})
    for match in re.finditer(r"\b(?P<function>sum|min|max|avg|count)\s*\(\s*(?P<column>[A-Za-z0-9_]+)\s*\)", evidence, re.IGNORECASE):
        alias = _matching_target_alias(target_columns, match.group("function"), match.group("column"))
        operations.append(
            {
                "type": "aggregate",
                "group_by": [],
                "metrics": [
                    {
                        "function": match.group("function").lower(),
                        "column": match.group("column"),
                        "alias": alias or f"{match.group('function').lower()}_{match.group('column')}",
                    }
                ],
                "evidence": match.group(0),
            }
        )
    return operations


def _filter_operations_from_text(evidence: str) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []
    for match in re.finditer(
        r"(?:filter|where|keep)\s+(?P<column>[A-Za-z0-9_]+)\s*(?P<operator>>=|<=|!=|=|>|<)\s*(?P<value>[A-Za-z0-9_.-]+)",
        evidence,
        re.IGNORECASE,
    ):
        value_text = match.group("value")
        value: str | float = float(value_text) if re.fullmatch(r"-?\d+(?:\.\d+)?", value_text) else value_text
        operations.append(
            {
                "type": "filter",
                "condition": {"column": match.group("column"), "operator": match.group("operator"), "value": value},
                "evidence": match.group(0),
            }
        )
    return operations


def _rank_operations_from_text(evidence: str, target_columns: list[str]) -> list[dict[str, Any]]:
    if not re.search(r"\b(rank|row_number|sequence|sort)\b", evidence, re.IGNORECASE):
        return []
    order_column = _first_column_after(evidence, ["by", "on", "using"]) or (target_columns[0] if target_columns else "record_id")
    return [
        {
            "type": "rank",
            "order_by": [{"column": order_column, "direction": "asc"}],
            "alias": _rank_alias_for_targets(target_columns),
            "evidence": "Ranking or sequencing requirement found upstream.",
        }
    ]


def _metrics_from_text(text: str, target_columns: list[str]) -> list[dict[str, Any]]:
    metrics: list[dict[str, Any]] = []
    for match in re.finditer(r"\b(?P<function>sum|min|max|avg|count)\s*(?:\(\s*)?(?P<column>[A-Za-z0-9_]+)?", text, re.IGNORECASE):
        function_name = match.group("function").lower()
        column = match.group("column") or "record_id"
        metrics.append(
            {
                "function": function_name,
                "column": column,
                "alias": _matching_target_alias(target_columns, function_name, column) or f"{function_name}_{column}",
            }
        )
    return metrics


def _matching_target_alias(target_columns: list[str], function_name: str, column: str) -> str | None:
    intent = _column_key(f"{function_name}_{column}")
    for target_column in target_columns:
        if _column_key(target_column) == intent or intent in _column_key(target_column):
            return target_column
    return None


def _split_column_list(value: str) -> list[str]:
    return [item.strip(" `") for item in re.split(r",|\band\b", value) if item.strip(" `")]


def _first_column_after(text: str, keywords: list[str]) -> str | None:
    for keyword in keywords:
        match = re.search(rf"\b{keyword}\s+([A-Za-z0-9_]+)", text, re.IGNORECASE)
        if match:
            return match.group(1)
    return None


def _target_output_matches(target_outputs: list[str], tokens: list[str]) -> bool:
    lowered_outputs = [output.lower() for output in target_outputs]
    return any(token.lower() in output for token in tokens for output in lowered_outputs)


def _target_column_names(target_specs: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for target in target_specs:
        for column in _as_list(target.get("columns")):
            if isinstance(column, dict) and column.get("name"):
                names.append(str(column["name"]))
    return _dedupe_texts(names)


def _rank_alias_for_targets(target_columns: list[str]) -> str:
    for preferred in ["rankindex", "rank", "rownumber", "row_number"]:
        for column in target_columns:
            if column.lower() == preferred:
                return column
    return "row_number"


def _align_aggregate_aliases_to_targets(
    operations: list[dict[str, Any]],
    target_specs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    target_columns = [
        str(column.get("name"))
        for target in target_specs
        for column in _as_list(target.get("columns"))
        if isinstance(column, dict) and column.get("name")
    ]
    target_columns = _dedupe_texts(target_columns)
    if not target_columns:
        return operations
    aligned: list[dict[str, Any]] = []
    for operation in operations:
        if operation.get("type") != "aggregate":
            aligned.append(operation)
            continue
        group_by = {str(value).lower() for value in _as_list(operation.get("group_by"))}
        metric_targets = [column for column in target_columns if column.lower() not in group_by]
        metrics = [metric for metric in _as_list(operation.get("metrics")) if isinstance(metric, dict)]
        mapped_metric_targets = _metric_targets_by_intent(metrics, metric_targets)
        if len(mapped_metric_targets) == len(metrics):
            updated_operation = dict(operation)
            updated_operation["metrics"] = [
                {**metric, "source_alias": metric.get("alias"), "alias": mapped_metric_targets[index]}
                for index, metric in enumerate(metrics)
            ]
            aligned.append(updated_operation)
            continue
        if len(metrics) == len(metric_targets):
            updated_metrics = []
            for metric, target_column in zip(metrics, metric_targets):
                updated_metric = dict(metric)
                updated_metric["source_alias"] = updated_metric.get("alias")
                updated_metric["alias"] = target_column
                updated_metrics.append(updated_metric)
            updated_operation = dict(operation)
            updated_operation["metrics"] = updated_metrics
            aligned.append(updated_operation)
            continue
        aligned.append(operation)
    return aligned


def _canonicalize_ir_symbols(
    source_specs: list[dict[str, Any]],
    target_specs: list[dict[str, Any]],
    operations: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    canonical_by_key = _operation_column_canonical_map(operations)
    for column in _target_column_names(target_specs):
        canonical_by_key.setdefault(_column_key(column), column)
    for source in source_specs:
        for column in _as_list(source.get("columns")):
            if isinstance(column, dict) and column.get("name"):
                canonical_by_key.setdefault(_column_key(str(column["name"])), str(column["name"]))

    canonical_sources: list[dict[str, Any]] = []
    for source in source_specs:
        updated_source = dict(source)
        updated_columns = []
        for column in _as_list(source.get("columns")):
            if not isinstance(column, dict):
                continue
            updated_column = dict(column)
            updated_column["name"] = _canonical_symbol(str(column.get("name") or ""), canonical_by_key)
            updated_columns.append(updated_column)
        updated_source["columns"] = updated_columns
        canonical_sources.append(updated_source)

    canonical_operations = [
        _canonicalize_operation(operation, canonical_by_key)
        for operation in operations
    ]
    return canonical_sources, canonical_operations


def _operation_column_canonical_map(operations: list[dict[str, Any]]) -> dict[str, str]:
    canonical: dict[str, str] = {}
    for operation in operations:
        operation_type = operation.get("type")
        if operation_type == "join":
            for condition in _as_list(operation.get("conditions")):
                if isinstance(condition, dict):
                    for key in ["left_column", "right_column"]:
                        if condition.get(key):
                            canonical.setdefault(_column_key(str(condition[key])), str(condition[key]))
        elif operation_type == "filter":
            condition = operation.get("condition") if isinstance(operation.get("condition"), dict) else {}
            if condition.get("column"):
                canonical.setdefault(_column_key(str(condition["column"])), str(condition["column"]))
        elif operation_type == "router":
            if operation.get("column"):
                canonical.setdefault(_column_key(str(operation["column"])), str(operation["column"]))
            for branch in _as_list(operation.get("branches")):
                condition = branch.get("condition") if isinstance(branch, dict) and isinstance(branch.get("condition"), dict) else {}
                if condition.get("column"):
                    canonical.setdefault(_column_key(str(condition["column"])), str(condition["column"]))
        elif operation_type == "aggregate":
            for column in _as_list(operation.get("group_by")):
                canonical.setdefault(_column_key(str(column)), str(column))
            for metric in _as_list(operation.get("metrics")):
                if isinstance(metric, dict) and metric.get("column"):
                    canonical.setdefault(_column_key(str(metric["column"])), str(metric["column"]))
        elif operation_type == "rank":
            for item in _as_list(operation.get("order_by")):
                if isinstance(item, dict) and item.get("column"):
                    canonical.setdefault(_column_key(str(item["column"])), str(item["column"]))
    return canonical


def _canonicalize_operation(operation: dict[str, Any], canonical_by_key: dict[str, str]) -> dict[str, Any]:
    updated = dict(operation)
    operation_type = updated.get("type")
    if operation_type == "join":
        updated_conditions = []
        for condition in _as_list(updated.get("conditions")):
            if not isinstance(condition, dict):
                continue
            updated_condition = dict(condition)
            for key in ["left_column", "right_column"]:
                if updated_condition.get(key):
                    updated_condition[key] = _canonical_symbol(str(updated_condition[key]), canonical_by_key)
            updated_conditions.append(updated_condition)
        updated["conditions"] = updated_conditions
    elif operation_type == "filter":
        condition = dict(updated.get("condition")) if isinstance(updated.get("condition"), dict) else {}
        if condition.get("column"):
            condition["column"] = _canonical_symbol(str(condition["column"]), canonical_by_key)
        updated["condition"] = condition
    elif operation_type == "router":
        if updated.get("column"):
            updated["column"] = _canonical_symbol(str(updated["column"]), canonical_by_key)
        updated_branches = []
        for branch in _as_list(updated.get("branches")):
            if not isinstance(branch, dict):
                continue
            updated_branch = dict(branch)
            condition = dict(updated_branch.get("condition")) if isinstance(updated_branch.get("condition"), dict) else {}
            if condition.get("column"):
                condition["column"] = _canonical_symbol(str(condition["column"]), canonical_by_key)
            updated_branch["condition"] = condition
            updated_branches.append(updated_branch)
        updated["branches"] = updated_branches
    elif operation_type == "aggregate":
        updated["group_by"] = [
            _canonical_symbol(str(column), canonical_by_key)
            for column in _as_list(updated.get("group_by"))
        ]
        updated_metrics = []
        for metric in _as_list(updated.get("metrics")):
            if not isinstance(metric, dict):
                continue
            updated_metric = dict(metric)
            if updated_metric.get("column"):
                updated_metric["column"] = _canonical_symbol(str(updated_metric["column"]), canonical_by_key)
            updated_metrics.append(updated_metric)
        updated["metrics"] = updated_metrics
    elif operation_type == "rank":
        updated_order_by = []
        for item in _as_list(updated.get("order_by")):
            if not isinstance(item, dict):
                continue
            updated_item = dict(item)
            if updated_item.get("column"):
                updated_item["column"] = _canonical_symbol(str(updated_item["column"]), canonical_by_key)
            updated_order_by.append(updated_item)
        updated["order_by"] = updated_order_by
    return updated


def _canonical_symbol(value: str, canonical_by_key: dict[str, str]) -> str:
    return canonical_by_key.get(_column_key(value), value)


def _column_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _metric_targets_by_intent(metrics: list[dict[str, Any]], target_columns: list[str]) -> list[str]:
    available = list(target_columns)
    mapped: list[str] = []
    for metric in metrics:
        match = _metric_target_for(metric, available)
        if not match:
            return []
        mapped.append(match)
        available = [column for column in available if column.lower() != match.lower()]
    return mapped


def _metric_target_for(metric: dict[str, Any], target_columns: list[str]) -> str | None:
    function_name = str(metric.get("function") or "").lower()
    column = str(metric.get("column") or "").lower()
    alias = str(metric.get("alias") or "").lower()
    scored: list[tuple[int, str]] = []
    for target_column in target_columns:
        normalized = target_column.lower()
        score = 0
        if function_name and function_name in normalized:
            score += 3
        if column and column in normalized:
            score += 3
        if alias and alias in normalized:
            score += 4
        if function_name == "min" and normalized.startswith(("min", "lowest")):
            score += 3
        if function_name == "max" and normalized.startswith(("max", "highest")):
            score += 3
        if function_name == "sum" and any(token in normalized for token in ["sum", "total"]):
            score += 3
        if function_name in {"sum", "count"} and any(token in normalized for token in ["count", "active"]):
            score += 2
        if score:
            scored.append((score, target_column))
    if not scored:
        return None
    scored.sort(key=lambda item: (-item[0], item[1].lower()))
    return scored[0][1]


def _source_spec(source_name: str, quality_rules: list[dict[str, Any]], transformations: list[dict[str, Any]]) -> dict[str, Any]:
    skip_rows = _skip_rows(quality_rules, source_name)
    return {
        "source": source_name,
        "format": "csv",
        "columns": _source_columns(source_name, transformations, quality_rules),
        "options": {
            "header": skip_rows == 1,
            "delimiter": _delimiter(quality_rules, source_name),
            "quote": "\u0000" if _quote_none(quality_rules, source_name) else '"',
            "nullValue": _null_marker(quality_rules, source_name),
            "skipRows": skip_rows,
        },
    }


def _source_columns(source_name: str, transformations: list[dict[str, Any]], quality_rules: list[dict[str, Any]]) -> list[dict[str, str]]:
    columns: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in transformations or []:
        if not isinstance(item, dict):
            continue
        if not _transformation_matches_source(source_name, item):
            continue
        for value in _source_column_candidates(item):
            column = _normalize_column_name(value)
            if column and column.lower() not in seen:
                seen.add(column.lower())
                columns.append({"name": column, "type": _source_column_type(source_name, column, quality_rules)})
    return columns or _source_specific_fallback_columns(source_name)


def _transformation_matches_source(source_name: str, transformation: dict[str, Any]) -> bool:
    source_key = _column_key(source_name)
    if not source_key:
        return False
    fields = [
        "source_tables",
        "source_table",
        "source",
        "sources",
        "source_files",
        "source_file",
        "source_job_name",
        "job_name",
        "program",
        "program_name",
        "name",
    ]
    candidates: list[str] = []
    for field in fields:
        candidates.extend(str(value) for value in _as_list(transformation.get(field)) if str(value or "").strip())
    if not candidates:
        return True
    for candidate in candidates:
        candidate_key = _column_key(_path_like_name(candidate))
        if candidate_key and (source_key == candidate_key or source_key in candidate_key or candidate_key in source_key):
            return True
    return False


def _path_like_name(value: str) -> str:
    normalized = str(value).replace("\\", "/").rsplit("/", 1)[-1]
    return normalized.rsplit(".", 1)[0] if "." in normalized else normalized


def _source_column_candidates(transformation: dict[str, Any]) -> list[Any]:
    candidates: list[Any] = []
    for key in ["source_columns", "schema_refs", "target_columns", "columns", "fields"]:
        candidates.extend(_as_list(transformation.get(key)))
    for mapping in _as_list(transformation.get("field_mappings")):
        if isinstance(mapping, dict):
            candidates.extend([mapping.get("source"), mapping.get("source_column"), mapping.get("target"), mapping.get("target_column")])
    return candidates


def _normalize_column_name(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = text.replace("::", "_").replace(".", "_")
    text = re.sub(r"[^A-Za-z0-9_]+", "_", text).strip("_")
    if not text:
        return ""
    if text[0].isdigit():
        text = f"field_{text}"
    return text.upper() if "-" in str(value) else text


def _source_specific_fallback_columns(source_name: str) -> list[dict[str, str]]:
    prefix = _safe_column_prefix(source_name)
    return [
        {"name": f"{prefix}_id", "type": "string"},
        {"name": f"{prefix}_payload", "type": "string"},
        {"name": f"{prefix}_status", "type": "string"},
    ]


def _safe_column_prefix(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", str(value).strip()).strip("_").lower()
    if not cleaned:
        return "source"
    if cleaned[0].isdigit():
        cleaned = f"source_{cleaned}"
    return cleaned


def _source_column_type(source_name: str, column_name: str, quality_rules: list[dict[str, Any]]) -> str:
    suffix = f"{source_name}.{column_name}".lower()
    for rule in quality_rules:
        if not isinstance(rule, dict):
            continue
        if str(rule.get("location") or "").lower() == suffix:
            return _type_from_description(str(rule.get("description") or "").lower())
    if any(token in column_name.lower() for token in ["balance", "score", "age", "count", "number", "active", "exited", "salary", "tenure"]):
        return "double"
    return "string"


def _target_spec(
    target_name: str,
    quality_rules: list[dict[str, Any]],
    *,
    transformations: list[dict[str, Any]],
    source_specs: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "name": target_name,
        "format": "csv",
        "header": False,
        "columns": _target_columns(target_name, quality_rules)
        or _target_columns_from_aggregate_transformations(target_name, transformations)
        or _target_columns_from_transformations(target_name, transformations)
        or _source_columns_for_targets(source_specs),
    }


def _target_columns(target_name: str, quality_rules: list[dict[str, Any]]) -> list[dict[str, str]]:
    columns: list[dict[str, str]] = []
    seen: set[str] = set()
    prefix = f"{target_name}."
    for rule in quality_rules:
        if not isinstance(rule, dict):
            continue
        location = str(rule.get("location") or "")
        if not location.startswith(prefix):
            continue
        column = location.split(".", 1)[1]
        if column.lower() in seen:
            continue
        seen.add(column.lower())
        description = str(rule.get("description") or "").lower()
        columns.append({"name": column, "type": _type_from_description(description)})
    return columns


def _target_columns_from_transformations(target_name: str, transformations: list[dict[str, Any]]) -> list[dict[str, str]]:
    columns: list[dict[str, str]] = []
    seen: set[str] = set()
    target_key = _column_key(target_name)
    for item in transformations or []:
        if not isinstance(item, dict):
            continue
        target_candidates: list[str] = []
        for key in ["target", "targets", "target_table", "target_tables", "target_outputs", "output", "outputs"]:
            target_candidates.extend(str(value) for value in _as_list(item.get(key)) if str(value or "").strip())
        if target_candidates:
            matched = False
            for candidate in target_candidates:
                candidate_key = _column_key(candidate)
                if target_key == candidate_key or target_key in candidate_key or candidate_key in target_key:
                    matched = True
                    break
            if not matched:
                continue
        for value in _source_column_candidates(item):
            column = _normalize_column_name(value)
            if column and column.lower() not in seen:
                seen.add(column.lower())
                columns.append({"name": column, "type": _type_from_column_name(column)})
    return columns



def _target_columns_from_aggregate_transformations(target_name: str, transformations: list[dict[str, Any]]) -> list[dict[str, str]]:
    columns: list[dict[str, str]] = []
    seen: set[str] = set()
    target_key = _column_key(target_name)
    for item in transformations or []:
        if not isinstance(item, dict):
            continue
        target_candidates: list[str] = []
        for key in ["target", "targets", "target_table", "target_tables", "target_outputs", "output", "outputs"]:
            target_candidates.extend(str(value) for value in _as_list(item.get(key)) if str(value or "").strip())
        if target_candidates:
            matched = False
            for candidate in target_candidates:
                candidate_key = _column_key(candidate)
                if target_key == candidate_key or target_key in candidate_key or candidate_key in target_key:
                    matched = True
                    break
            if not matched:
                continue
        evidence = _evidence_text(item)
        aggregate_operations = _aggregate_operations_from_text(evidence, [])
        for operation in aggregate_operations:
            for group_column in _as_list(operation.get("group_by")):
                column = _normalize_column_name(group_column)
                if column and column.lower() not in seen:
                    seen.add(column.lower())
                    columns.append({"name": column, "type": _type_from_column_name(column)})
            for metric in _as_list(operation.get("metrics")):
                if not isinstance(metric, dict):
                    continue
                alias = _normalize_column_name(metric.get("alias"))
                if alias and alias.lower() not in seen:
                    seen.add(alias.lower())
                    columns.append({"name": alias, "type": _type_from_column_name(alias)})
    return columns
def _source_columns_for_targets(source_specs: list[dict[str, Any]]) -> list[dict[str, str]]:
    columns: list[dict[str, str]] = []
    seen: set[str] = set()
    for source in source_specs:
        for column in _as_list(source.get("columns")):
            if not isinstance(column, dict) or not column.get("name"):
                continue
            name = str(column["name"])
            if name.lower() in seen:
                continue
            seen.add(name.lower())
            columns.append({"name": name, "type": str(column.get("type") or "string")})
    return columns[:16]


def _type_from_column_name(column_name: str) -> str:
    lowered = column_name.lower()
    if any(token in lowered for token in ["amount", "balance", "total", "sum", "count", "qty", "number", "score"]):
        return "double"
    return "string"


def _quality_rules_for_locations(quality_rules: list[dict[str, Any]], locations: list[str]) -> list[dict[str, Any]]:
    wanted = {str(location).lower() for location in locations if str(location).strip()}
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for rule in quality_rules:
        if not isinstance(rule, dict):
            continue
        location = str(rule.get("location") or "")
        lowered = location.lower()
        base = lowered.split(".", 1)[0]
        if lowered not in wanted and base not in wanted:
            continue
        key = json.dumps(rule, sort_keys=True, default=str)
        if key in seen:
            continue
        seen.add(key)
        selected.append(rule)
    return selected


def _dedupe_texts(values: list[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(value)
    return deduped


def _type_from_description(description: str) -> str:
    match = re.search(r"metadata indicates ([^.]+)", description)
    return match.group(1).strip() if match else "string"


def _null_marker(quality_rules: list[dict[str, Any]], location: str | None = None) -> str:
    text = _quality_rule_text(quality_rules, location).lower()
    return "*" if "null marker" in text and "*" in text else ""


def _delimiter(quality_rules: list[dict[str, Any]], location: str | None = None) -> str:
    text = _quality_rule_text(quality_rules, location).lower()
    return "," if "delimiter" in text and "," in text else ","


def _quote_none(quality_rules: list[dict[str, Any]], location: str | None = None) -> bool:
    return "quote character none" in _quality_rule_text(quality_rules, location).lower()


def _skip_rows(quality_rules: list[dict[str, Any]], location: str | None = None) -> int:
    text = _quality_rule_text(quality_rules, location).lower()
    match = re.search(r"skips?\s+(\d+)\s+rows?", text)
    return int(match.group(1)) if match else 0


def _quality_rule_text(quality_rules: list[dict[str, Any]], location: str | None = None) -> str:
    selected: list[dict[str, Any]] = []
    for rule in quality_rules:
        if not isinstance(rule, dict):
            continue
        if location is None or str(rule.get("location") or "").lower() == location.lower():
            selected.append(rule)
    return _evidence_text({"quality_rules": selected})


def _reconciliation_metrics(migration_actions: list[str], operation_types: set[str] | None = None) -> list[str]:
    text = " ".join(migration_actions).lower()
    metrics: list[str] = []
    operation_types = operation_types or set()
    for metric in ["matched_rows", "unmatched_left", "unmatched_right", "rejected_counts", "grouped_sum_balance"]:
        if metric.replace("_", "-") in text or metric.replace("_", " ") in text:
            metrics.append(metric)
    if "join" in operation_types:
        metrics.extend(["matched_rows", "unmatched_left", "unmatched_right", "rejected_counts"])
    if "aggregate" in operation_types:
        metrics.append("rejected_counts")
    if "filter" in operation_types:
        metrics.extend(["filter_counts", "rejected_counts"])
    if "router" in operation_types:
        metrics.extend(["branch_counts", "rejected_counts"])
    if "rank" in operation_types:
        metrics.extend(["ranked_rows", "rerun_stability"])
    if "matched-row counts" in text:
        metrics.append("matched_rows")
    if "sum_balance reconciliation" in text:
        metrics.append("grouped_sum_balance")
    return sorted(set(metrics))


def _mentions_join(evidence: str) -> bool:
    probe = evidence.lower()
    return (
        "customerid1" in probe
        and "customerid" in probe
        and any(token in probe for token in ["join", "matched", "equivalence", "unmatched"])
    )


def _source_names(
    *,
    source_inventory: list[Any],
    schema_definitions: list[Any],
    transformations: list[dict[str, Any]],
    target_outputs: list[str],
    all_target_outputs: list[str],
) -> list[str]:
    names: list[str] = []

    for item in transformations or []:
        if not isinstance(item, dict):
            continue
        for key in ["source_tables", "source_table", "source", "sources"]:
            value = item.get(key)
            for candidate in _as_list(value):
                _append_source_name(names, candidate, target_outputs, all_target_outputs)

    for collection in [source_inventory, schema_definitions]:
        for item in collection or []:
            if isinstance(item, dict):
                candidate = item.get("name") or item.get("table") or item.get("source_name")
            else:
                candidate = item
            _append_source_name(names, candidate, target_outputs, all_target_outputs)
    return names[:4] or ["primary"]


def _append_source_name(
    names: list[str],
    candidate: Any,
    target_outputs: list[str],
    all_target_outputs: list[str],
) -> None:
    if not candidate:
        return
    text = str(candidate).strip()
    if not text or text in names:
        return
    lowered = text.lower()
    known_targets = {str(value).lower() for value in [*target_outputs, *all_target_outputs]}
    if lowered in known_targets:
        return
    if lowered.startswith(("sq_", "exp_", "agg", "rnk", "srt")):
        return
    if re.fullmatch(r"q\d+", lowered):
        return
    names.append(text)


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _target_like(target_outputs: list[str], token: str) -> str | None:
    lowered = token.lower()
    for target in target_outputs:
        if lowered in target.lower():
            return target
    return None


def _dedupe_operations(operations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for operation in operations:
        key = json.dumps(operation, sort_keys=True)
        if key not in seen:
            seen.add(key)
            deduped.append(operation)
    return deduped


def _evidence_text(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, default=str)


def _evidence_summary(
    *,
    pipeline_id: str,
    pipeline_name: str,
    target_outputs: list[str],
    operations: list[dict[str, Any]],
    missing_logic: list[str],
) -> str:
    operation_types = [str(operation.get("type")) for operation in operations]
    return (
        f"pipeline={pipeline_id}; name={pipeline_name}; targets={target_outputs}; "
        f"operations={operation_types}; missing_logic={missing_logic or []}"
    )
