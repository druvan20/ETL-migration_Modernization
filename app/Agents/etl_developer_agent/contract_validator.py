from __future__ import annotations

import json
from collections import Counter
from typing import Any

from app.Agents.etl_developer_agent.models import (
    BuildContract,
    CandidateRemediation,
    RemediationPatchOperation,
    ValidationFailureClass,
    ValidationResult,
    ValidationSeverity,
)


CONTRACT_VALIDATION_CATEGORY = "contract_semantic"


def validate_build_contract(contract: BuildContract, *, boundary: bool = False) -> list[ValidationResult]:
    """Strictly validate a frozen Agent 5 contract before artifact generation."""
    results: list[ValidationResult] = []
    for pipeline in contract.pipelines:
        if not isinstance(pipeline, dict):
            continue
        results.extend(_validate_pipeline_contract(pipeline, boundary=boundary))
    if not results:
        results.append(
            ValidationResult(
                check_name="contract_semantic_validation",
                status="PASS",
                message="Frozen BuildContract semantic checks passed",
                path="build_contract",
                severity=ValidationSeverity.WARNING,
                metadata={"category": CONTRACT_VALIDATION_CATEGORY, "boundary": boundary},
            )
        )
    return results


def lint_agent5_contract_boundary(contract: BuildContract) -> list[ValidationResult]:
    """Agent 2 -> Agent 5 boundary linter using the same strict semantic checks."""
    return validate_build_contract(contract, boundary=True)


def failure_key(result: ValidationResult) -> str:
    return "::".join(
        [
            result.pipeline_id or "unknown_pipeline",
            result.failure_class.value if result.failure_class else "UNKNOWN_FAILURE",
            result.step_id or "unknown_step",
            result.referenced_symbol or "unknown_symbol",
        ]
    )


def _validate_pipeline_contract(pipeline: dict[str, Any], *, boundary: bool) -> list[ValidationResult]:
    ir = pipeline.get("migration_ir")
    if not isinstance(ir, dict):
        return []
    _ensure_ir_metadata(ir)
    operations = [operation for operation in ir.get("operations", []) if isinstance(operation, dict)]
    source_columns = _source_columns_by_name(ir)
    target_columns = _target_columns_by_name(ir)
    results: list[ValidationResult] = []
    results.extend(_column_lineage_reachability(pipeline, operations, source_columns, target_columns, boundary))
    results.extend(_target_schema_consistency(pipeline, operations, target_columns, source_columns, boundary))
    results.extend(_source_resolution(pipeline, operations, source_columns, boundary))
    results.extend(_join_key_existence(pipeline, operations, source_columns, boundary))
    results.extend(_router_branch_coverage(pipeline, operations, boundary))
    return results


def _ensure_ir_metadata(ir: dict[str, Any]) -> None:
    ir.setdefault("ir_schema_version", "migration_ir.v2")
    ir.setdefault("ir_revision", 0)


def _column_lineage_reachability(
    pipeline: dict[str, Any],
    operations: list[dict[str, Any]],
    source_columns: dict[str, set[str]],
    target_columns: dict[str, set[str]],
    boundary: bool,
) -> list[ValidationResult]:
    available = _initial_available_columns(source_columns)
    failures: list[ValidationResult] = []
    for index, operation in enumerate(operations):
        step_id = _step_id(operation, index)
        required = _operation_required_columns(operation)
        for column in sorted(required):
            if column not in available:
                failures.append(
                    _failure(
                        pipeline=pipeline,
                        check_name="contract_column_lineage_reachability",
                        failure_class=ValidationFailureClass.MISSING_COLUMN,
                        message="IR step references a column that is not reachable from the current semantic frame",
                        step_id=step_id,
                        referenced_symbol=column,
                        available_symbols=sorted(available),
                        candidate_remediations=_missing_column_remediations(pipeline, step_id, column, available),
                        boundary=boundary,
                    )
                )
        available = _apply_operation_columns(operation, available, target_columns)
    return failures


def _target_schema_consistency(
    pipeline: dict[str, Any],
    operations: list[dict[str, Any]],
    target_columns: dict[str, set[str]],
    source_columns: dict[str, set[str]],
    boundary: bool,
) -> list[ValidationResult]:
    flattened_targets = _flatten_target_columns(target_columns)
    if not flattened_targets:
        return []
    target_specs = _target_column_specs(pipeline)
    produced = _final_produced_columns(operations, _initial_available_columns(source_columns), target_columns)
    final_step = _final_transform_step(operations)
    final_step_id = _step_id(final_step[1], final_step[0]) if final_step else "final_state"
    failures: list[ValidationResult] = []
    for column in sorted(flattened_targets):
        spec = target_specs.get(column, {})
        mapped_source = str(spec.get("source") or spec.get("source_column") or "").strip()
        mapping_type = str(spec.get("mapping_type") or "").strip().lower()
        if column in produced or (mapped_source and mapped_source in produced) or mapping_type == "constant":
            continue
        failures.append(
            _failure(
                pipeline=pipeline,
                check_name="contract_target_schema_consistency",
                failure_class=ValidationFailureClass.TARGET_SCHEMA_MISMATCH,
                message="Target schema column is not produced by the final IR state",
                step_id=final_step_id,
                referenced_symbol=column,
                available_symbols=sorted(produced),
                candidate_remediations=_target_schema_remediations(pipeline, final_step, column, produced),
                boundary=boundary,
                metadata={"target_columns": sorted(flattened_targets), "produced_columns": sorted(produced)},
            )
        )
    return failures


def _source_resolution(
    pipeline: dict[str, Any],
    operations: list[dict[str, Any]],
    source_columns: dict[str, set[str]],
    boundary: bool,
) -> list[ValidationResult]:
    if len(source_columns) <= 1:
        return []
    failures: list[ValidationResult] = []
    joined_frame_available = False
    for index, operation in enumerate(operations):
        if operation.get("type") == "join":
            joined_frame_available = True
            continue
        if operation.get("type") not in {"filter", "router", "aggregate", "rank"}:
            continue
        if operation.get("source"):
            continue
        required = _operation_required_columns(operation)
        if not required:
            continue
        if joined_frame_available and all(column in _initial_available_columns(source_columns) for column in required):
            continue
        candidates = [
            source
            for source, columns in source_columns.items()
            if all(column in columns for column in required)
        ]
        if len(candidates) == 1:
            continue
        failures.append(
            _failure(
                pipeline=pipeline,
                check_name="contract_source_resolution",
                failure_class=ValidationFailureClass.AMBIGUOUS_SOURCE,
                message="IR operation source is ambiguous or under-specified",
                step_id=_step_id(operation, index),
                referenced_symbol=",".join(sorted(required)),
                available_symbols=sorted(source_columns),
                candidate_remediations=_source_selection_remediations(pipeline, index, candidates),
                boundary=boundary,
                metadata={
                    "required_columns": sorted(required),
                    "candidate_sources": candidates,
                    "source_columns": {source: sorted(columns) for source, columns in source_columns.items()},
                },
            )
        )
    return failures


def _join_key_existence(
    pipeline: dict[str, Any],
    operations: list[dict[str, Any]],
    source_columns: dict[str, set[str]],
    boundary: bool,
) -> list[ValidationResult]:
    failures: list[ValidationResult] = []
    for index, operation in enumerate(operations):
        if operation.get("type") != "join":
            continue
        condition = _as_list(operation.get("conditions"))[0] if _as_list(operation.get("conditions")) else {}
        left_source = str(operation.get("left_source") or operation.get("left") or "")
        right_source = str(operation.get("right_source") or operation.get("right") or "")
        for side, source, key_name in [
            ("left", left_source, str(condition.get("left_column") or "")),
            ("right", right_source, str(condition.get("right_column") or "")),
        ]:
            if not key_name:
                continue
            columns = source_columns.get(source, set())
            if key_name in columns:
                continue
            failures.append(
                _failure(
                    pipeline=pipeline,
                    check_name="contract_join_key_existence",
                    failure_class=ValidationFailureClass.JOIN_KEY_MISSING,
                    message="Join key is missing from the declared join source",
                    step_id=_step_id(operation, index),
                    referenced_symbol=key_name,
                    available_symbols=sorted(columns),
                    candidate_remediations=_join_key_remediations(pipeline, index, side, source, columns),
                    boundary=boundary,
                    metadata={"side": side, "source": source},
                )
            )
    return failures


def _router_branch_coverage(
    pipeline: dict[str, Any],
    operations: list[dict[str, Any]],
    boundary: bool,
) -> list[ValidationResult]:
    failures: list[ValidationResult] = []
    for index, operation in enumerate(operations):
        if operation.get("type") != "router":
            continue
        branches = [branch for branch in _as_list(operation.get("branches")) if isinstance(branch, dict)]
        has_default = any(
            isinstance(branch.get("condition"), dict)
            and branch["condition"].get("operator") == "otherwise"
            for branch in branches
        )
        duplicates = _duplicate_predicates(branches)
        if has_default and not duplicates:
            continue
        failures.append(
            _failure(
                pipeline=pipeline,
                check_name="contract_router_branch_coverage",
                failure_class=ValidationFailureClass.BRANCH_COVERAGE,
                message="Router branch coverage is incomplete or ambiguous",
                step_id=_step_id(operation, index),
                referenced_symbol=str(operation.get("column") or "router"),
                available_symbols=[json.dumps(branch.get("condition"), sort_keys=True, default=str) for branch in branches],
                candidate_remediations=_router_remediations(pipeline, index, has_default),
                boundary=boundary,
                metadata={"missing_default_branch": not has_default, "duplicate_predicates": duplicates},
            )
        )
    return failures


def _missing_column_remediations(
    pipeline: dict[str, Any],
    step_id: str,
    column: str,
    available: set[str],
) -> list[CandidateRemediation]:
    return [
        CandidateRemediation(
            remediation_id=f"{pipeline.get('pipeline_id')}_{step_id}_{column}_manual",
            remediation_type="MANUAL_REVIEW",
            description=f"Column {column} is not in scope; upstream lineage or IR source mapping must be corrected.",
            confidence_hint=0.0,
            deterministic=False,
            evidence={"available_symbols": sorted(available)},
            risks=["Cannot infer missing lineage without explicit upstream evidence."],
        )
    ]


def _target_schema_remediations(
    pipeline: dict[str, Any],
    final_step: tuple[int, dict[str, Any]] | None,
    column: str,
    produced: set[str],
) -> list[CandidateRemediation]:
    if not final_step:
        return []
    index, operation = final_step
    path_prefix = f"/pipelines/{pipeline.get('pipeline_id')}/migration_ir/operations/{index}"
    remediations = [
        CandidateRemediation(
            remediation_id=f"{pipeline.get('pipeline_id')}_{column}_manual_target",
            remediation_type="MANUAL_REVIEW",
            description=f"Target column {column} is not produced; select an explicit mapping, constant, group-by, or any_value semantics.",
            confidence_hint=0.0,
            deterministic=False,
            evidence={"produced_columns": sorted(produced), "final_step_type": operation.get("type")},
            risks=["Changing target grain or semantics requires human confirmation."],
        )
    ]
    if operation.get("type") == "aggregate":
        remediations.append(
            CandidateRemediation(
                remediation_id=f"{pipeline.get('pipeline_id')}_{column}_add_group_by",
                remediation_type="ADD_GROUP_BY",
                description=f"Add {column} to aggregate group_by if the target grain should include it.",
                confidence_hint=0.45,
                deterministic=False,
                patch=[
                    RemediationPatchOperation(
                        op="add",
                        path=f"{path_prefix}/group_by/-",
                        value=column,
                    )
                ],
                evidence={"target_column": column},
                risks=["May change aggregate grain and row counts."],
            )
        )
    return remediations


def _source_selection_remediations(
    pipeline: dict[str, Any],
    operation_index: int,
    candidates: list[str],
) -> list[CandidateRemediation]:
    remediations: list[CandidateRemediation] = []
    for source in candidates:
        remediations.append(
            CandidateRemediation(
                remediation_id=f"{pipeline.get('pipeline_id')}_select_{source}_{operation_index}",
                remediation_type="SELECT_SOURCE",
                description=f"Bind operation {operation_index} to source {source}.",
                confidence_hint=0.5,
                deterministic=len(candidates) == 1,
                patch=[
                    RemediationPatchOperation(
                        op="add",
                        path=f"/pipelines/{pipeline.get('pipeline_id')}/migration_ir/operations/{operation_index}/source",
                        value=source,
                    )
                ],
                evidence={"candidate_source": source},
                risks=["Wrong source selection changes business semantics."],
            )
        )
    if not remediations:
        remediations.append(
            CandidateRemediation(
                remediation_id=f"{pipeline.get('pipeline_id')}_source_manual_{operation_index}",
                remediation_type="MANUAL_REVIEW",
                description="No single source contains all required columns; upstream IR needs explicit operation lineage.",
                confidence_hint=0.0,
                deterministic=False,
            )
        )
    return remediations


def _join_key_remediations(
    pipeline: dict[str, Any],
    operation_index: int,
    side: str,
    source: str,
    columns: set[str],
) -> list[CandidateRemediation]:
    return [
        CandidateRemediation(
            remediation_id=f"{pipeline.get('pipeline_id')}_join_{operation_index}_{side}_manual",
            remediation_type="FIX_JOIN_KEY",
            description=f"Select an explicit {side} join key for source {source}.",
            confidence_hint=0.0,
            deterministic=False,
            evidence={"source": source, "available_columns": sorted(columns)},
            risks=["Join key selection must preserve source workflow semantics."],
        )
    ]


def _router_remediations(pipeline: dict[str, Any], operation_index: int, has_default: bool) -> list[CandidateRemediation]:
    if has_default:
        return []
    return [
        CandidateRemediation(
            remediation_id=f"{pipeline.get('pipeline_id')}_router_default_{operation_index}",
            remediation_type="ADD_ROUTER_DEFAULT",
            description="Add an explicit otherwise branch to the router.",
            confidence_hint=0.8,
            deterministic=True,
            patch=[
                RemediationPatchOperation(
                    op="add",
                    path=f"/pipelines/{pipeline.get('pipeline_id')}/migration_ir/operations/{operation_index}/branches/-",
                    value={"target": "UNMATCHED_DEFAULT", "condition": {"operator": "otherwise"}},
                )
            ],
            risks=["Default target must be confirmed if no declared target exists."],
        )
    ]


def _failure(
    *,
    pipeline: dict[str, Any],
    check_name: str,
    failure_class: ValidationFailureClass,
    message: str,
    step_id: str,
    referenced_symbol: str,
    available_symbols: list[str],
    candidate_remediations: list[CandidateRemediation],
    boundary: bool,
    metadata: dict[str, Any] | None = None,
) -> ValidationResult:
    pipeline_id = str(pipeline.get("pipeline_id") or "unknown_pipeline")
    payload = {
        "category": "upstream_contract" if boundary else CONTRACT_VALIDATION_CATEGORY,
        "pipeline_id": pipeline_id,
        "step_id": step_id,
        "failure_class": failure_class.value,
        "referenced_symbol": referenced_symbol,
        "available_symbols": available_symbols,
        **(metadata or {}),
    }
    return ValidationResult(
        check_name=check_name,
        status="FAIL",
        message=f"{message}: {json.dumps(payload, sort_keys=True, default=str)}",
        path="build_contract",
        failure_class=failure_class,
        severity=ValidationSeverity.BLOCKING,
        pipeline_id=pipeline_id,
        step_id=step_id,
        referenced_symbol=referenced_symbol,
        available_symbols=available_symbols,
        candidate_remediations=candidate_remediations,
        metadata=payload,
    )


def _source_columns_by_name(ir: dict[str, Any]) -> dict[str, set[str]]:
    columns_by_source: dict[str, set[str]] = {}
    for source in _as_list(ir.get("sources")):
        if not isinstance(source, dict):
            continue
        name = str(source.get("source") or source.get("name") or "")
        if not name:
            continue
        columns_by_source[name] = {
            str(column.get("name"))
            for column in _as_list(source.get("columns"))
            if isinstance(column, dict) and column.get("name")
        }
    return columns_by_source


def _target_columns_by_name(ir: dict[str, Any]) -> dict[str, set[str]]:
    columns_by_target: dict[str, set[str]] = {}
    for target in _as_list(ir.get("targets")):
        if not isinstance(target, dict):
            continue
        name = str(target.get("name") or "target")
        columns_by_target[name] = {
            str(column.get("name"))
            for column in _as_list(target.get("columns"))
            if isinstance(column, dict) and column.get("name")
        }
    return columns_by_target


def _target_column_specs(pipeline: dict[str, Any]) -> dict[str, dict[str, Any]]:
    ir = pipeline.get("migration_ir") if isinstance(pipeline.get("migration_ir"), dict) else {}
    specs: dict[str, dict[str, Any]] = {}
    for target in _as_list(ir.get("targets")):
        if not isinstance(target, dict):
            continue
        for column in _as_list(target.get("columns")):
            if isinstance(column, dict) and column.get("name"):
                specs[str(column["name"])] = column
    return specs


def _initial_available_columns(source_columns: dict[str, set[str]]) -> set[str]:
    available: set[str] = set()
    for columns in source_columns.values():
        available.update(columns)
    return available


def _operation_required_columns(operation: dict[str, Any]) -> set[str]:
    operation_type = operation.get("type")
    required: set[str] = set()
    if operation_type == "join":
        for condition in _as_list(operation.get("conditions")):
            if isinstance(condition, dict):
                required.update(str(condition.get(key)) for key in ["left_column", "right_column"] if condition.get(key))
    elif operation_type == "filter":
        condition = operation.get("condition") if isinstance(operation.get("condition"), dict) else {}
        if condition.get("column"):
            required.add(str(condition["column"]))
    elif operation_type == "router":
        if operation.get("column"):
            required.add(str(operation["column"]))
        for branch in _as_list(operation.get("branches")):
            condition = branch.get("condition") if isinstance(branch, dict) and isinstance(branch.get("condition"), dict) else {}
            if condition.get("column"):
                required.add(str(condition["column"]))
    elif operation_type == "aggregate":
        required.update(str(column) for column in _as_list(operation.get("group_by")) if column)
        for metric in _as_list(operation.get("metrics")):
            if isinstance(metric, dict) and metric.get("column"):
                required.add(str(metric["column"]))
    elif operation_type == "rank":
        for item in _as_list(operation.get("order_by")):
            if isinstance(item, dict) and item.get("column"):
                required.add(str(item["column"]))
    return required


def _apply_operation_columns(operation: dict[str, Any], available: set[str], target_columns: dict[str, set[str]]) -> set[str]:
    operation_type = operation.get("type")
    if operation_type == "aggregate":
        produced = {str(column) for column in _as_list(operation.get("group_by")) if column}
        for metric in _as_list(operation.get("metrics")):
            if isinstance(metric, dict) and metric.get("alias"):
                produced.add(str(metric["alias"]))
        for mapping in _as_list(operation.get("any_value_mappings")):
            if isinstance(mapping, dict) and mapping.get("alias"):
                produced.add(str(mapping["alias"]))
        for constant in _as_list(operation.get("constants")):
            if isinstance(constant, dict) and constant.get("alias"):
                produced.add(str(constant["alias"]))
        return produced
    if operation_type == "rank":
        return {*available, str(operation.get("alias") or "row_number")}
    if operation_type == "write" and target_columns:
        target_name = str(operation.get("target") or "")
        expected = target_columns.get(target_name) or _flatten_target_columns(target_columns)
        return {column for column in available if column in expected}
    return set(available)


def _final_produced_columns(
    operations: list[dict[str, Any]],
    initial_columns: set[str],
    target_columns: dict[str, set[str]],
) -> set[str]:
    available = set(initial_columns)
    for operation in operations:
        if operation.get("type") == "write":
            continue
        available = _apply_operation_columns(operation, available, target_columns)
    return available


def _final_transform_step(operations: list[dict[str, Any]]) -> tuple[int, dict[str, Any]] | None:
    for index in range(len(operations) - 1, -1, -1):
        if operations[index].get("type") not in {"read", "write"}:
            return index, operations[index]
    return None


def _flatten_target_columns(target_columns: dict[str, set[str]]) -> set[str]:
    flattened: set[str] = set()
    for columns in target_columns.values():
        flattened.update(columns)
    return flattened


def _duplicate_predicates(branches: list[dict[str, Any]]) -> list[str]:
    encoded = [
        json.dumps(branch.get("condition"), sort_keys=True, default=str)
        for branch in branches
        if isinstance(branch.get("condition"), dict) and branch.get("condition", {}).get("operator") != "otherwise"
    ]
    return sorted(predicate for predicate, count in Counter(encoded).items() if count > 1)


def _step_id(operation: dict[str, Any], index: int) -> str:
    return str(operation.get("step_id") or operation.get("id") or f"step_{index:03d}_{operation.get('type', 'unknown')}")


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]
