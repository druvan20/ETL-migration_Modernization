from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.Agents.etl_developer_agent.models import BuildContract, IRRepairAttempt, ValidationResult


def write_contract_audit_report(
    *,
    run_id: str,
    output_dir: Path,
    contract: BuildContract,
    failures: list[ValidationResult],
    repair_attempts: list[IRRepairAttempt],
) -> str:
    audit_path = output_dir / "docs" / "json" / "agent2_contract_audit.json"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    items = []
    for failure in failures:
        attribution = _attribute_failure(contract, failure)
        items.append(
            {
                "pipeline_id": failure.pipeline_id,
                "failure_key": "::".join(
                    [
                        failure.pipeline_id or "unknown_pipeline",
                        failure.failure_class.value if failure.failure_class else "UNKNOWN_FAILURE",
                        failure.step_id or "unknown_step",
                        failure.referenced_symbol or "unknown_symbol",
                    ]
                ),
                "failure_class": failure.failure_class.value if failure.failure_class else None,
                "attribution": attribution,
                "evidence": {
                    "referenced_symbol": failure.referenced_symbol,
                    "available_symbols": failure.available_symbols,
                    "check_name": failure.check_name,
                },
                "resolved": _was_resolved(failure, repair_attempts),
                "repair_attempt_ref": _repair_attempt_ref(failure, repair_attempts),
            }
        )
    counts = Counter(item["attribution"] for item in items)
    total = max(len(items), 1)
    payload = {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "items": items,
        "aggregate_stats": {key: round(value / total, 4) for key, value in counts.items()},
    }
    audit_path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str), encoding="utf-8")
    return audit_path.as_posix()


def _attribute_failure(contract: BuildContract, failure: ValidationResult) -> str:
    symbol = failure.referenced_symbol
    if not symbol:
        return "GENUINELY_AMBIGUOUS_INPUT"
    pipeline = _pipeline_by_id(contract, failure.pipeline_id or "")
    ir = pipeline.get("migration_ir") if isinstance(pipeline.get("migration_ir"), dict) else {}
    source_symbols = {
        str(column.get("name"))
        for source in _as_list(ir.get("sources"))
        if isinstance(source, dict)
        for column in _as_list(source.get("columns"))
        if isinstance(column, dict) and column.get("name")
    }
    if failure.failure_class and failure.failure_class.value == "AMBIGUOUS_SOURCE":
        return "GENUINELY_AMBIGUOUS_INPUT"
    if symbol in source_symbols and symbol not in set(failure.available_symbols):
        return "AGENT5_NORMALIZATION"
    return "UPSTREAM_AGENT2"


def _was_resolved(failure: ValidationResult, attempts: list[IRRepairAttempt]) -> bool:
    key = _failure_key(failure)
    return any(attempt.failure_key == key and attempt.decision == "PATCH_APPLIED" for attempt in attempts)


def _repair_attempt_ref(failure: ValidationResult, attempts: list[IRRepairAttempt]) -> str | None:
    key = _failure_key(failure)
    for attempt in attempts:
        if attempt.failure_key == key:
            return f"ir_repair_attempt:{attempt.attempt_number}:{attempt.pipeline_id}"
    return None


def _failure_key(failure: ValidationResult) -> str:
    return "::".join(
        [
            failure.pipeline_id or "unknown_pipeline",
            failure.failure_class.value if failure.failure_class else "UNKNOWN_FAILURE",
            failure.step_id or "unknown_step",
            failure.referenced_symbol or "unknown_symbol",
        ]
    )


def _pipeline_by_id(contract: BuildContract, pipeline_id: str) -> dict[str, Any]:
    for pipeline in contract.pipelines:
        if str(pipeline.get("pipeline_id") or "") == pipeline_id:
            return pipeline
    return {}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]
