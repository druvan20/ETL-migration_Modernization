# filename: schemas/analysis_package.py

"""Pydantic models describing Agent 1's Legacy Analysis Package.

Agent 1's sample report (legacy_analysis_report.json) uses slightly different
top-level naming (`transformation_steps`, `schema_inventory`, `data_lineage`,
`legacy_sources`, ...) than the canonical `analysis_package` contract defined
in the LLD. This module:

  1. Defines the canonical Pydantic shape used everywhere inside Agent 2.
  2. Provides ``AnalysisPackage.from_raw_report`` which adapts the raw Agent 1
     payload into the canonical shape, so no downstream node ever has to know
     which naming convention the upstream file used.

Every leaf model declares ``extra='allow'`` so we never lose upstream fields —
useful when Agent 1 evolves faster than this contract.
"""
from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ConfidenceLevel = Literal["High", "Medium", "Low"]


def _confidence(value: Any) -> str | None:
    if value is None:
        return None
    normalised = str(value).strip().lower()
    return {
        "high": "High",
        "medium": "Medium",
        "low": "Low",
    }.get(normalised)


def _source_ref(ref: Any) -> str | None:
    if not isinstance(ref, dict):
        return str(ref) if ref else None
    file_ref = ref.get("file") or ref.get("file_id") or ref.get("source_file_id")
    start = ref.get("start_line") or ref.get("line")
    end = ref.get("end_line")
    if file_ref and start and end:
        return f"{file_ref}#L{start}-L{end}"
    if file_ref and start:
        return f"{file_ref}#L{start}"
    return file_ref


def _line_range(ref: Any) -> list[int] | None:
    if not isinstance(ref, dict):
        return None
    start = ref.get("start_line") or ref.get("line")
    end = ref.get("end_line")
    if start and end:
        return [int(start), int(end)]
    if start:
        return [int(start), int(start)]
    return None


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _stringify_list(values: Any) -> list[str]:
    out = []
    for value in _as_list(values):
        if value is None:
            continue
        if isinstance(value, str):
            out.append(value)
        elif isinstance(value, dict):
            text = (
                value.get("raw")
                or value.get("expression")
                or value.get("condition")
                or value.get("sql")
            )
            if not text and value.get("function"):
                text = (
                    f"{value.get('function')}({value.get('column', '*')})"
                    + (
                        f" GROUP BY {', '.join(value.get('group_by') or [])}"
                        if value.get("group_by")
                        else ""
                    )
                )
            if not text and value.get("left_column") and value.get("right_column"):
                text = f"{value.get('left_column')} = {value.get('right_column')}"
            out.append(text or json.dumps(value, sort_keys=True))
        else:
            out.append(str(value))
    return out


def _normalise_manifest(raw: dict[str, Any]) -> list[dict[str, Any]]:
    manifest = raw.get("repository_manifest") or raw.get("legacy_sources")
    if manifest:
        return manifest
    repo = raw.get("repository_metadata") or {}
    return [
        {
            "file_id": f.get("file_id"),
            "file_path": f.get("file_path")
            or f.get("relative_path")
            or f.get("absolute_path"),
            "language": f.get("language") or f.get("extension") or "unknown",
            "size_bytes": f.get("size_bytes"),
            "checksum_sha256": f.get("checksum_sha256") or f.get("sha256"),
            "parser_used": f.get("parser_used"),
            **{
                k: v
                for k, v in f.items()
                if k not in {"sha256", "relative_path", "absolute_path"}
            },
        }
        for f in repo.get("file_inventory", [])
    ]


def _source_file_id_from_ref(ref: Any) -> str | None:
    if isinstance(ref, dict):
        value = ref.get("file_id") or ref.get("file") or ref.get("source_file_id")
        return str(value) if value else None
    if isinstance(ref, str) and ref:
        return ref.split("#", 1)[0]
    return None


def _derive_schema_catalog_from_available_evidence(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Create conservative schema placeholders when Agent 1 only found source evidence.

    Some repositories contain orchestration/config/procedural files where Agent 1
    cannot extract a table schema. Agent 2 still needs a schema section to render
    a complete documentation package, so keep the placeholders explicitly marked
    as source-file evidence rather than inferred tables.
    """
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    dep_graph = raw.get("dependency_graphs") or raw.get("data_lineage") or {}
    nodes = dep_graph.get("nodes", []) if isinstance(dep_graph, dict) else []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        table = node.get("table") or node.get("table_name") or node.get("id")
        if not table or str(table) in seen:
            continue
        seen.add(str(table))
        out.append({
            **node,
            "table": str(table),
            "key_columns": node.get("key_columns") or node.get("primary_keys") or [],
            "columns": node.get("columns") or [],
            "schema_status": "derived_from_lineage_node",
        })

    if out:
        return out

    for source in _normalise_manifest(raw):
        if not isinstance(source, dict):
            continue
        table = source.get("file_path") or source.get("file_id")
        if not table or str(table) in seen:
            continue
        seen.add(str(table))
        out.append({
            "table": str(table),
            "columns": [],
            "key_columns": [],
            "pii_columns": [],
            "source_file_id": source.get("file_id"),
            "source_file_path": source.get("file_path"),
            "language": source.get("language"),
            "schema_status": "not_extracted_source_file_placeholder",
            "confidence": "Low",
        })
    return out


def _normalise_schema_catalog(raw: dict[str, Any]) -> list[dict[str, Any]]:
    schema_catalog = raw.get("schema_catalog") or raw.get("schema_inventory") or []
    out = []
    for s in schema_catalog:
        item = dict(s)
        item["table"] = item.get("table") or item.get("table_name")
        item["key_columns"] = item.get("key_columns") or item.get("primary_keys") or []
        item["confidence"] = _confidence(item.get("confidence")) or item.get("confidence")
        out.append(item)
    return out or _derive_schema_catalog_from_available_evidence(raw)


def _derive_transformations_from_review_items(raw: dict[str, Any]) -> list[dict[str, Any]]:
    derived: list[dict[str, Any]] = []
    candidate_sets = [
        raw.get("business_rules") or [],
        raw.get("low_confidence_business_rules") or [],
    ]
    for candidates in candidate_sets:
        for index, rule in enumerate(_as_list(candidates), start=len(derived) + 1):
            if not isinstance(rule, dict):
                continue
            rule_id = str(rule.get("rule_id") or rule.get("id") or f"review_rule_{index}")
            if any(step.get("source_rule_id") == rule_id for step in derived):
                continue
            source_ref = (
                rule.get("source_code_reference")
                or rule.get("citation")
                or rule.get("code_citation")
                or rule.get("affected_code_reference")
                or rule.get("source_ref")
            )
            confidence = _confidence(rule.get("confidence")) or "Low"
            description = (
                rule.get("description")
                or rule.get("inferred_intent")
                or rule.get("suggested_clarification")
                or "Review-required legacy behavior"
            )
            derived.append({
                "step_id": str(rule.get("step_id") or f"derived_{rule_id}"),
                "source_rule_id": rule_id,
                "source_file_id": (
                    rule.get("source_file_id")
                    or _source_file_id_from_ref(source_ref)
                ),
                "description": description,
                "operation_type": str(
                    rule.get("operation_type")
                    or rule.get("rule_type")
                    or rule.get("category")
                    or "review_required"
                ),
                "source_tables": [],
                "target_tables": [],
                "filter_predicates": [],
                "join_conditions": [],
                "aggregations": [],
                "pseudocode": rule.get("inferred_intent"),
                "evidence": {
                    "source_ref": rule.get("source_ref") or _source_ref(source_ref),
                    "line_range": _line_range(source_ref),
                    "confidence": confidence,
                    "confidence_reason": rule.get("confidence_reason"),
                    "derivation": "derived_from_business_rule_review_item",
                },
                "anti_patterns_detected": [],
            })

    if derived:
        return derived

    for index, question in enumerate(_flatten_open_questions(raw), start=1):
        source_ref = question.get("affected_code_reference") or question.get("source_ref")
        question_id = str(question.get("question_id") or f"open_question_{index}")
        derived.append({
            "step_id": str(question.get("related_step_id") or f"derived_{question_id}"),
            "source_question_id": question_id,
            "source_file_id": _source_file_id_from_ref(source_ref),
            "description": question.get("description") or "Open question requiring legacy behavior review",
            "operation_type": str(question.get("category") or "review_required"),
            "source_tables": [],
            "target_tables": [],
            "filter_predicates": [],
            "join_conditions": [],
            "aggregations": [],
            "evidence": {
                "source_ref": _source_ref(source_ref),
                "line_range": _line_range(source_ref),
                "confidence": "Low",
                "derivation": "derived_from_open_question",
            },
            "anti_patterns_detected": [],
        })
    return derived


def _normalise_transformations(raw: dict[str, Any]) -> list[dict[str, Any]]:
    transformations = (
        raw.get("transformation_metadata")
        or raw.get("transformation_steps")
        or raw.get("transformation_inventory")
        or []
    )
    out = []
    for step in transformations:
        item = dict(step)
        source_ref = item.get("source_code_reference")
        confidence = _confidence(item.get("confidence"))
        operation_type = item.get("operation_type") or item.get("transformation_type")
        anti_patterns = []
        for pattern in _as_list(item.get("anti_patterns_detected")):
            if isinstance(pattern, dict):
                anti_patterns.append(pattern)
            else:
                anti_patterns.append({
                    "pattern": str(pattern),
                    "severity": confidence or "Medium",
                    "note": "Detected by Agent 1.",
                })
        out.append({
            **item,
            "step_id": item.get("step_id") or item.get("transformation_id"),
            "segment_id": item.get("segment_id"),
            "source_file_id": item.get("source_file_id"),
            "description": item.get("description") or item.get("logic") or operation_type or "Transformation step",
            "operation_type": operation_type or "custom",
            "source_tables": item.get("source_tables") or item.get("inputs") or [],
            "target_tables": item.get("target_tables") or item.get("outputs") or [],
            "filter_predicates": _stringify_list(item.get("filter_predicates")),
            "join_conditions": _stringify_list(item.get("join_conditions")),
            "aggregations": _stringify_list(item.get("aggregations")),
            "pseudocode": item.get("pseudocode"),
            "evidence": item.get("evidence") or {
                "source_ref": _source_ref(source_ref),
                "line_range": _line_range(source_ref),
                "confidence": confidence,
                "confidence_reason": item.get("confidence_reason"),
            },
            "anti_patterns_detected": anti_patterns,
        })
    return out or _derive_transformations_from_review_items(raw)


def _normalise_column_lineage(raw: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for row in raw.get("column_lineage", []) or []:
        item = dict(row)
        out.append({
            **item,
            "target_table": item.get("target_table"),
            "target_column": item.get("target_column"),
            "source_tables": item.get("source_tables") or _as_list(item.get("source_table")),
            "source_columns": item.get("source_columns") or _as_list(item.get("source_column")),
            "transformation": item.get("transformation") or item.get("transformation_applied"),
            "via_step": item.get("via_step") or item.get("transformation_id"),
        })
    return out


def _dependency_graph_has_content(dep_graph: dict[str, Any]) -> bool:
    return bool(dep_graph.get("nodes") or dep_graph.get("edges"))


def _derive_dependency_graph_from_transformations(
    transformations: list[dict[str, Any]],
) -> dict[str, Any]:
    nodes_by_id: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str | None]] = set()

    def add_node(node_id: str, node_type: str) -> None:
        if not node_id:
            return
        existing = nodes_by_id.get(node_id)
        if existing:
            if existing.get("type") != node_type:
                existing["type"] = "intermediate"
            return
        nodes_by_id[node_id] = {
            "id": node_id,
            "type": node_type,
            "system": "derived_from_transformation_metadata",
        }

    for step in transformations:
        step_id = step.get("step_id")
        source_file_id = step.get("source_file_id")
        sources = [str(item) for item in step.get("source_tables", []) if item]
        targets = [str(item) for item in step.get("target_tables", []) if item]
        for source in sources:
            add_node(source, "source")
        for target in targets:
            add_node(target, "target")
        for source in sources:
            for target in targets:
                edge_key = (source, target, step_id)
                if edge_key in seen_edges:
                    continue
                seen_edges.add(edge_key)
                edges.append(
                    {
                        "from": source,
                        "to": target,
                        "via_step": step_id,
                        "derivation": "derived_from_transformation_metadata",
                    }
                )
        if not sources and not targets and source_file_id and step_id:
            add_node(str(source_file_id), "file")
            add_node(str(step_id), "transformation")
            edge_key = (str(source_file_id), str(step_id), step_id)
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                edges.append(
                    {
                        "from": str(source_file_id),
                        "to": str(step_id),
                        "via_step": step_id,
                        "derivation": "derived_from_source_file_evidence",
                    }
                )

    return {
        "graph_format": "adjacency_list",
        "nodes": list(nodes_by_id.values()),
        "edges": edges,
        "lineage_resolution_status": "derived_from_transformation_metadata",
        "usage_note": (
            "Agent 1 did not provide populated dependency graph nodes/edges; "
            "Agent 2 derived this graph from transformation source_tables and target_tables."
        ),
    }


def _normalise_dependency_graph(
    raw: dict[str, Any],
    transformations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    transformations = transformations or []
    dep_graph = raw.get("dependency_graphs") or raw.get("data_lineage")
    if isinstance(dep_graph, dict):
        if _dependency_graph_has_content(dep_graph):
            return dep_graph
        fallback = _derive_dependency_graph_from_transformations(transformations)
        return {**dep_graph, **fallback}
    table_lineage = raw.get("table_lineage") or {}
    if not isinstance(table_lineage, dict):
        return _derive_dependency_graph_from_transformations(transformations)
    nodes = [
        {
            "id": n.get("id") or n.get("table_name"),
            "type": n.get("type") or n.get("role"),
            "system": n.get("system"),
            **n,
        }
        for n in table_lineage.get("nodes", [])
    ]
    edges = [
        {
            "from": e.get("from") or e.get("source_table"),
            "to": e.get("to") or e.get("target_table"),
            "via_step": e.get("via_step") or e.get("extraction_id"),
            **e,
        }
        for e in table_lineage.get("edges", [])
    ]
    dep_graph = {
        "graph_format": table_lineage.get("graph_format", "adjacency_list"),
        "nodes": nodes,
        "edges": edges,
    }
    if _dependency_graph_has_content(dep_graph):
        return dep_graph
    return _derive_dependency_graph_from_transformations(transformations)


def _normalise_table_lineage(raw: dict[str, Any], dep_graph: dict[str, Any]) -> list[dict[str, Any]]:
    if raw.get("table_data_lineage"):
        return raw["table_data_lineage"]
    edges = dep_graph.get("edges", []) if isinstance(dep_graph, dict) else []
    return [
        {
            "from": e.get("from") or e.get("source_table"),
            "to": e.get("to") or e.get("target_table"),
            "via_step": e.get("via_step") or e.get("extraction_id"),
            **e,
        }
        for e in edges
        if (e.get("from") or e.get("source_table")) and (e.get("to") or e.get("target_table"))
    ]


def _normalise_business_rules(raw: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    seen_rule_ids: set[str] = set()
    rule_sources = [
        (raw.get("business_rules", []) or [], False),
        (raw.get("low_confidence_business_rules", []) or [], True),
    ]
    for rules, low_confidence_source in rule_sources:
        for rule in _as_list(rules):
            if not isinstance(rule, dict):
                continue
            item = dict(rule)
            rule_id = item.get("rule_id") or f"br_derived_{len(out) + 1}"
            if rule_id and str(rule_id) in seen_rule_ids:
                continue
            if rule_id:
                seen_rule_ids.add(str(rule_id))
            source_ref = (
                item.get("source_ref")
                or _source_ref(item.get("code_citation"))
                or _source_ref(item.get("citation"))
            )
            out.append({
                **item,
                "rule_id": rule_id,
                "description": item.get("description") or item.get("inferred_intent") or "Business rule",
                "extraction_method": item.get("extraction_method") or item.get("rule_type"),
                "source_ref": source_ref,
                "confidence": _confidence(item.get("confidence")),
                "flagged_for_review": bool(
                    item.get("flagged_for_review") or low_confidence_source
                ),
            })
    return out


def _flatten_dq_metadata(raw: dict[str, Any]) -> list[dict[str, Any]]:
    dq_metadata = raw.get("dq_metadata")
    if isinstance(dq_metadata, list):
        return dq_metadata
    findings = raw.get("data_quality_findings")
    if not isinstance(findings, dict):
        if "anti_patterns_summary" in raw:
            return raw["anti_patterns_summary"].get("details", [])
        return []
    out = []
    for category, values in findings.items():
        for value in _as_list(values):
            if not isinstance(value, dict):
                continue
            out.append({
                "pattern": value.get("pattern") or category,
                "location": value.get("location") or value.get("source_file_id"),
                "severity": _confidence(value.get("severity")) or value.get("severity"),
                "note": value.get("note") or value.get("description"),
                **value,
            })
    return out


def _flatten_error_metadata(raw: dict[str, Any]) -> list[dict[str, Any]]:
    error_meta = raw.get("error_handling_metadata")
    if isinstance(error_meta, list):
        return error_meta
    handling = raw.get("error_handling")
    if isinstance(handling, list):
        return handling
    if not isinstance(handling, dict):
        return []
    out = []
    for category, values in handling.items():
        if category == "confidence":
            continue
        for value in _as_list(values):
            if not isinstance(value, dict):
                continue
            out.append({
                "location": value.get("location") or value.get("source_file_id") or category,
                "pattern": value.get("pattern") or category,
                "behaviour": value.get("behaviour") or value.get("behavior") or value.get("value"),
                **value,
            })
    return out


def _normalise_execution(raw: dict[str, Any]) -> dict[str, Any]:
    execution = dict(raw.get("execution_metadata", {}) or {})
    operational_profile = dict(raw.get("operational_profile", {}) or {})
    scheduling = execution.get("scheduling_information") or {}
    parallel = execution.get("parallelisable_steps") or execution.get("parallel_execution_steps") or []
    flattened_parallel = [
        item
        for group in parallel
        for item in (group if isinstance(group, list) else [group])
    ]
    return {
        **execution,
        "frequency": execution.get("frequency") or scheduling.get("frequency") or operational_profile.get("frequency"),
        "avg_runtime_minutes": execution.get("avg_runtime_minutes") or operational_profile.get("avg_runtime_minutes"),
        "p99_runtime_minutes": execution.get("p99_runtime_minutes") or operational_profile.get("p99_runtime_minutes"),
        "sla_minutes": execution.get("sla_minutes") or scheduling.get("sla") or operational_profile.get("sla_minutes"),
        "concurrency_observed": execution.get("concurrency_observed") or operational_profile.get("concurrency_observed"),
        "topological_order": execution.get("topological_order") or execution.get("execution_sequence") or [],
        "parallelisable_steps": flattened_parallel,
    }


def _normalise_coverage(raw: dict[str, Any]) -> dict[str, Any]:
    if raw.get("coverage_metrics"):
        return raw["coverage_metrics"]
    rollup = raw.get("confidence_rollup") or {}
    if not rollup:
        return {}
    return {
        "total_elements_identified": rollup.get("total_elements_identified"),
        "field_level_coverage_pct": rollup.get("field_level_coverage_pct"),
        "meets_threshold": rollup.get("meets_threshold"),
        "threshold_pct": rollup.get("threshold_pct"),
        "pipeline_overall_tier": rollup.get("pipeline_overall_tier"),
        **(rollup.get("coverage_metrics") or {}),
    }


def _normalise_anti_patterns(raw: dict[str, Any]) -> dict[str, Any]:
    if raw.get("anti_patterns_summary"):
        return raw["anti_patterns_summary"]
    anti = raw.get("anti_patterns") or {}
    detected = anti.get("detected", []) if isinstance(anti, dict) else []
    summary = anti.get("summary", {}) if isinstance(anti, dict) else {}
    return {
        "total_detected": summary.get("total_detected", len(detected)),
        "by_severity": summary.get("by_severity", {}),
        "details": detected,
    }


def _normalise_confidence_scores(
    raw: dict[str, Any],
    transformations: list[dict[str, Any]],
    business_rules: list[dict[str, Any]],
) -> dict[str, float]:
    confidence_scores: dict[str, float] = dict(raw.get("confidence_scores", {}))
    level_to_score = {"High": 0.95, "Medium": 0.75, "Low": 0.4}
    for step in transformations:
        sid = step.get("step_id")
        level = (step.get("evidence") or {}).get("confidence")
        if sid and level in level_to_score and sid not in confidence_scores:
            confidence_scores[sid] = level_to_score[level]
    for rule in business_rules:
        rid = rule.get("rule_id")
        level = rule.get("confidence")
        if rid and level in level_to_score and rid not in confidence_scores:
            confidence_scores[rid] = level_to_score[level]
    return confidence_scores


def _flatten_open_questions(raw: dict[str, Any]) -> list[dict[str, Any]]:
    questions = raw.get("open_questions") or []
    if isinstance(questions, list):
        return [q for q in questions if isinstance(q, dict)]
    if not isinstance(questions, dict):
        return []
    out = []
    for category, values in questions.items():
        for value in _as_list(values):
            if not isinstance(value, dict):
                continue
            code_ref = value.get("affected_code_reference") or {}
            out.append({
                "question_id": value.get("question_id") or f"oq_{category}_{len(out) + 1}",
                "description": value.get("description") or value.get("suggested_clarification") or category,
                "related_step_id": value.get("related_step_id") or value.get("transformation_id"),
                "category": category,
                "source_ref": _source_ref(code_ref),
                **value,
            })
    return out


def _missing_handoff_questions(
    operational_profile: dict[str, Any],
    target_context: dict[str, Any],
) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = []
    operational_labels = {
        "frequency": "Confirm the pipeline execution frequency.",
        "schedule_cron": "Confirm the scheduler cron expression or trigger pattern.",
        "timezone": "Confirm the timezone used for scheduling and SLA measurement.",
        "avg_runtime_minutes": "Confirm the current average runtime in minutes.",
        "p99_runtime_minutes": "Confirm the P99 or worst-case runtime in minutes.",
        "sla_minutes": "Confirm the SLA target in minutes.",
        "daily_row_volume": "Confirm the expected daily row volume.",
        "peak_row_volume": "Confirm the expected peak row volume.",
        "concurrency_observed": "Confirm observed or expected concurrent pipeline runs.",
    }
    target_labels = {
        "target_cloud": "Confirm the target cloud or data platform.",
        "target_runtime_preference": "Confirm the preferred target runtime for transformations.",
        "target_storage_preference": "Confirm the preferred target storage or warehouse layer.",
        "target_orchestrator_preference": "Confirm the preferred target orchestration service.",
        "raw_retention_days": "Confirm raw-zone retention in days.",
        "curated_retention_days": "Confirm curated-zone retention in days.",
        "archive_retention_days": "Confirm archive retention in days.",
        "purge_policy": "Confirm the data purge policy.",
    }
    for field, description in operational_labels.items():
        if operational_profile.get(field) in (None, "", []):
            questions.append({
                "question_id": f"oq_operational_{field}",
                "description": description,
                "related_step_id": None,
                "category": "operational_profile",
                "source": "Agent 2 deterministic HITL checklist",
            })
    for field, description in target_labels.items():
        if target_context.get(field) in (None, "", []):
            questions.append({
                "question_id": f"oq_target_{field}",
                "description": description,
                "related_step_id": None,
                "category": "target_context",
                "source": "Agent 2 deterministic HITL checklist",
            })
    return questions


# --------------------------------------------------------------------------- #
# Leaf models                                                                 #
# --------------------------------------------------------------------------- #
class RepositoryManifestEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    file_id: str
    file_path: str
    language: str
    size_bytes: int | None = None
    checksum_sha256: str | None = None
    parser_used: str | None = None


class SchemaCatalogEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    table: str
    column_count: int | None = None
    row_count_estimate: int | None = None
    row_count_peak: int | None = None
    key_columns: list[str] = Field(default_factory=list)
    pii_columns: list[str] = Field(default_factory=list)
    columns: list[dict[str, Any]] = Field(default_factory=list)


class Evidence(BaseModel):
    model_config = ConfigDict(extra="allow")

    source_ref: str | None = None
    line_range: list[int] | None = None
    confidence: ConfidenceLevel | None = None
    confidence_reason: str | None = None


class TransformationStep(BaseModel):
    model_config = ConfigDict(extra="allow")

    step_id: str
    segment_id: str | None = None
    source_file_id: str | None = None
    description: str
    operation_type: str
    source_tables: list[str] = Field(default_factory=list)
    target_tables: list[str] = Field(default_factory=list)
    filter_predicates: list[str] = Field(default_factory=list)
    join_conditions: list[str] = Field(default_factory=list)
    aggregations: list[str] = Field(default_factory=list)
    pseudocode: str | None = None
    evidence: Evidence | None = None
    anti_patterns_detected: list[dict[str, Any]] = Field(default_factory=list)


class LineageNode(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    type: str | None = None
    system: str | None = None


class LineageEdge(BaseModel):
    """Edge in the dependency/lineage graph.

    The upstream JSON uses the reserved word ``from`` as a key, so we expose
    it as ``from_`` in Python and map it via a Pydantic alias.
    ``populate_by_name=True`` lets callers construct the model with either
    ``from_=...`` or ``**{"from": ...}``.
    """

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    from_: str = Field(alias="from")
    to: str
    via_step: str | None = None


class DependencyGraph(BaseModel):
    model_config = ConfigDict(extra="allow")

    graph_format: str = "adjacency_list"
    nodes: list[LineageNode] = Field(default_factory=list)
    edges: list[LineageEdge] = Field(default_factory=list)


class BusinessRule(BaseModel):
    model_config = ConfigDict(extra="allow")

    rule_id: str
    description: str
    extraction_method: str | None = None
    source_ref: str | None = None
    confidence: ConfidenceLevel | None = None
    flagged_for_review: bool = False


class ExecutionMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")

    frequency: str | None = None
    avg_runtime_minutes: float | None = None
    p99_runtime_minutes: float | None = None
    sla_minutes: float | None = None
    concurrency_observed: int | None = None
    evidence_source: str | None = None
    topological_order: list[str] = Field(default_factory=list)
    parallelisable_steps: list[str] = Field(default_factory=list)


class ColumnLineageEntry(BaseModel):
    model_config = ConfigDict(extra="allow")

    target_column: str
    target_table: str
    source_columns: list[str] = Field(default_factory=list)
    source_tables: list[str] = Field(default_factory=list)
    transformation: str | None = None
    via_step: str | None = None


class DQIssue(BaseModel):
    model_config = ConfigDict(extra="allow")

    pattern: str
    location: str | None = None
    severity: ConfidenceLevel | str | None = None
    note: str | None = None


class ErrorHandlingPattern(BaseModel):
    model_config = ConfigDict(extra="allow")

    location: str
    pattern: str
    behaviour: str | None = None


class OpenQuestion(BaseModel):
    model_config = ConfigDict(extra="allow")

    question_id: str
    description: str
    related_step_id: str | None = None


class Stakeholder(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: str
    name_or_team: str
    responsibility: str | None = None


class KPI(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    definition: str
    consumed_by: str | None = None


class OperationalRequirement(BaseModel):
    model_config = ConfigDict(extra="allow")

    requirement: str
    target: str
    current_performance: str | None = None


class ComplianceItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    regulation: str
    description: str
    status: str | None = None
    owner: str | None = None


class MigrationSuccessCriterion(BaseModel):
    model_config = ConfigDict(extra="allow")

    criterion_id: str
    description: str
    validation_method: str | None = None
    owner: str | None = None


# --------------------------------------------------------------------------- #
# Root package                                                                #
# --------------------------------------------------------------------------- #
class AnalysisPackage(BaseModel):
    """Full Legacy Analysis Package — Agent 1 → Agent 2 contract."""

    model_config = ConfigDict(extra="allow")

    pipeline_id: str
    report_id: str | None = None
    schema_version: str = "1.0.0"
    generated_at_utc: str | None = None
    generated_by: dict[str, Any] = Field(default_factory=dict)
    source_ingestion: dict[str, Any] = Field(default_factory=dict)

    repository_manifest: list[RepositoryManifestEntry] = Field(default_factory=list)
    schema_catalog: list[SchemaCatalogEntry] = Field(default_factory=list)
    column_lineage: list[ColumnLineageEntry] = Field(default_factory=list)
    table_data_lineage: list[LineageEdge] = Field(default_factory=list)
    transformation_metadata: list[TransformationStep] = Field(default_factory=list)
    execution_metadata: ExecutionMetadata = Field(default_factory=ExecutionMetadata)
    business_rules: list[BusinessRule] = Field(default_factory=list)
    semantic_findings: dict[str, Any] = Field(default_factory=dict)
    dq_metadata: list[DQIssue] = Field(default_factory=list)
    error_handling_metadata: list[ErrorHandlingPattern] = Field(default_factory=list)
    confidence_scores: dict[str, float] = Field(default_factory=dict)
    dependency_graphs: DependencyGraph = Field(default_factory=DependencyGraph)
    open_questions: list[OpenQuestion] = Field(default_factory=list)
    coverage_metrics: dict[str, Any] = Field(default_factory=dict)
    anti_patterns_summary: dict[str, Any] = Field(default_factory=dict)
    artifacts_produced: list[dict[str, Any]] = Field(default_factory=list)
    stakeholders: list[Stakeholder] = Field(default_factory=list)
    kpis: list[KPI] = Field(default_factory=list)
    operational_requirements: list[OperationalRequirement] = Field(default_factory=list)
    compliance_context: list[ComplianceItem] = Field(default_factory=list)
    migration_success_criteria: list[MigrationSuccessCriterion] = Field(default_factory=list)
    operational_profile: dict[str, Any] = Field(default_factory=dict)
    target_context: dict[str, Any] = Field(default_factory=dict)
    orchestrator_rework_instruction: dict[str, Any] | None = None

    # --------------------------------------------------------------------- #
    # Adapter — maps Agent 1 sample-JSON naming into the LLD contract       #
    # --------------------------------------------------------------------- #
    # filename: schemas/analysis_package.py (replace from_raw_report method only)
    @classmethod
    def from_raw_report(cls, raw: dict[str, Any]) -> "AnalysisPackage":
        """Build an AnalysisPackage from a raw legacy_analysis_report.json dict.

        Field-name differences between the sample report and the LLD contract
        are bridged here so downstream nodes always see the canonical schema.

        Also deterministically synthesises an ``open_questions`` entry for every
        Low-confidence transformation step that doesn't already have one. This
        is required by CHECK_4 (confidence_propagation) and avoids relying on
        upstream Agent 1 to consistently emit linkage.
        """
        provenance = raw.get("provenance") or {}
        repository_metadata = raw.get("repository_metadata") or {}

        # --- Manifest -----------------------------------------------------
        manifest = _normalise_manifest(raw)

        # --- Schema catalog ----------------------------------------------
        schema_catalog = _normalise_schema_catalog(raw)

        # --- Transformations ---------------------------------------------
        transformations = _normalise_transformations(raw)

        # --- Dependency graph --------------------------------------------
        dep_graph = _normalise_dependency_graph(raw, transformations)

        # --- Column-level lineage (may be derived later) -----------------
        column_lineage = _normalise_column_lineage(raw)

        # --- Table-level lineage edges -----------------------------------
        table_lineage = _normalise_table_lineage(raw, dep_graph)

        # --- Execution metadata ------------------------------------------
        execution = _normalise_execution(raw)
        operational_profile = dict(raw.get("operational_profile", {}) or {})
        target_context = dict(raw.get("target_context", {}) or {})

        # --- DQ + error handling -----------------------------------------
        dq_metadata = _flatten_dq_metadata(raw)
        error_meta = _flatten_error_metadata(raw)

        # --- Business rules + confidence scores --------------------------
        business_rules = _normalise_business_rules(raw)
        confidence_scores = _normalise_confidence_scores(
            raw,
            transformations,
            business_rules,
        )

        # --- Semantic findings -------------------------------------------
        coverage_metrics = _normalise_coverage(raw)
        anti_patterns_summary = _normalise_anti_patterns(raw)
        raw_semantic_findings = raw.get("semantic_findings")
        if isinstance(raw_semantic_findings, dict):
            semantic_findings = raw_semantic_findings
        elif isinstance(raw_semantic_findings, list):
            semantic_findings = {
                "findings": raw_semantic_findings,
                "coverage_metrics": coverage_metrics,
                "anti_patterns_summary": anti_patterns_summary,
            }
        else:
            semantic_findings = {
            "coverage_metrics": coverage_metrics,
            "anti_patterns_summary": anti_patterns_summary,
            }

        # --- Open questions ----------------------------------------------
        open_questions = _flatten_open_questions(raw)
        existing_qids = {oq.get("question_id") for oq in open_questions}
        if "operational_profile" in raw or "target_context" in raw:
            for question in _missing_handoff_questions(operational_profile, target_context):
                if question["question_id"] not in existing_qids:
                    open_questions.append(question)
                    existing_qids.add(question["question_id"])

        # (a) Legacy: business-rule-driven OQs if upstream didn't provide any
        if not open_questions:
            for rule in business_rules:
                if rule.get("flagged_for_review"):
                    open_questions.append({
                        "question_id": f"oq_{rule['rule_id']}",
                        "description": rule.get("description", ""),
                        "related_step_id": None,
                    })

        # (b) Deterministic synthesis for Low-confidence transformation steps
        #     so CHECK_4 (confidence_propagation) can pass without invoking
        #     the LLM patch loop. The question_id deliberately embeds the
        #     step_id so substring matching in CHECK_4 succeeds.
        existing_step_refs = {
            oq.get("related_step_id")
            for oq in open_questions
            if oq.get("related_step_id")
        }
        existing_qids = {oq.get("question_id") for oq in open_questions}
        for step in transformations:
            sid = step.get("step_id")
            level = (step.get("evidence") or {}).get("confidence")
            qid = f"oq_auto_{sid}" if sid else None
            source_rule_id = step.get("source_rule_id")
            has_existing_review_question = bool(
                source_rule_id
                and any(str(source_rule_id) in str(existing_qid) for existing_qid in existing_qids)
            )
            if (
                sid
                and level == "Low"
                and not has_existing_review_question
                and sid not in existing_step_refs
                and qid not in existing_qids
            ):
                desc_snippet = (step.get("description") or "").strip()[:120]
                open_questions.append({
                    "question_id": qid,
                    "description": (
                        f"Step '{sid}' ({desc_snippet}) was extracted with Low "
                        "confidence. Please confirm the inferred logic before sign-off."
                    ),
                    "related_step_id": sid,
                })
                existing_qids.add(qid)

        # (c) Same for Low-confidence business rules without linkage
        for rule in business_rules:
            rid = rule.get("rule_id")
            level = rule.get("confidence")
            qid = f"oq_auto_{rid}" if rid else None
            has_existing_review_question = bool(
                rid and any(str(rid) in str(existing_qid) for existing_qid in existing_qids)
            )
            if (
                rid
                and level == "Low"
                and not has_existing_review_question
                and qid not in existing_qids
            ):
                open_questions.append({
                    "question_id": qid,
                    "description": (
                        f"Business rule '{rid}' was extracted with Low confidence: "
                        f"{rule.get('description', '')[:120]}. Please confirm."
                    ),
                    "related_step_id": None,
                })
                existing_qids.add(qid)

        return cls(
            pipeline_id=(
                raw.get("pipeline_id")
                or repository_metadata.get("pipeline_id")
                or "unknown_pipeline"
            ),
            report_id=raw.get("report_id") or provenance.get("report_id"),
            schema_version=raw.get("schema_version") or provenance.get("schema_version") or "1.0.0",
            generated_at_utc=raw.get("generated_at_utc") or provenance.get("generated_at_utc"),
            generated_by=raw.get("generated_by") or provenance.get("generated_by", {}),
            source_ingestion=(
                raw.get("source_ingestion")
                or raw.get("ingestion_outcome")
                or {
                    "source_root": repository_metadata.get("workspace_path")
                    or repository_metadata.get("source_location"),
                    "commit_sha": (
                        repository_metadata.get("version_commit_details") or {}
                    ).get("commit_hash"),
                    "files_scanned": len(manifest),
                    "files_parsed_successfully": len(manifest),
                    "files_failed": 0,
                    "failure_details": [],
                }
            ),
            repository_manifest=manifest,
            schema_catalog=schema_catalog,
            column_lineage=column_lineage,
            table_data_lineage=table_lineage,
            transformation_metadata=transformations,
            execution_metadata=execution,
            business_rules=business_rules,
            semantic_findings=semantic_findings,
            dq_metadata=dq_metadata,
            error_handling_metadata=error_meta,
            confidence_scores=confidence_scores,
            dependency_graphs=dep_graph if dep_graph else {"nodes": [], "edges": []},
            open_questions=open_questions,
            coverage_metrics=coverage_metrics,
            anti_patterns_summary=anti_patterns_summary,
            artifacts_produced=(
                raw.get("artifacts_produced")
                or (raw.get("artifacts_manifest") or {}).get("artifacts", [])
            ),
            stakeholders=raw.get("stakeholders", []),
            kpis=raw.get("kpis") or raw.get("key_performance_indicators", []),
            operational_requirements=(
                raw.get("operational_requirements")
                or raw.get("sla_operational_requirements")
                or []
            ),
            compliance_context=(
                raw.get("compliance_context")
                or raw.get("regulatory_context")
                or []
            ),
            migration_success_criteria=(
                raw.get("migration_success_criteria")
                or raw.get("success_criteria")
                or []
            ),
            operational_profile=operational_profile,
            target_context=target_context,
            orchestrator_rework_instruction=raw.get("orchestrator_rework_instruction"),
        )
