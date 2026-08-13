from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from app.Agents.etl_developer_agent.contract_validator import failure_key, validate_build_contract
from app.Agents.etl_developer_agent.models import (
    BuildContract,
    IRRepairAttempt,
    LLMIrPatchProposal,
    RemediationPatchOperation,
    ValidationResult,
    ValidationSeverity,
)


@dataclass
class IRRepairResult:
    contract: BuildContract
    patch_applied: bool
    unresolved_failures: list[ValidationResult] = field(default_factory=list)
    repair_attempts: list[IRRepairAttempt] = field(default_factory=list)
    escalated_pipeline_ids: set[str] = field(default_factory=set)


def resolve_ir_ambiguities(
    contract: BuildContract,
    validation_results: list[ValidationResult],
    *,
    attempt_number: int,
    seen_failure_keys: set[str] | None = None,
    llm_patch_planner: Callable[[BuildContract, ValidationResult, dict[str, Any]], LLMIrPatchProposal] | None = None,
) -> IRRepairResult:
    """Apply deterministic patches first, then bounded LLM IR patches when enabled."""
    seen_failure_keys = seen_failure_keys or set()
    patched_contract = contract.model_copy(deep=True)
    attempts: list[IRRepairAttempt] = []
    unresolved: list[ValidationResult] = []
    patch_applied = False

    for failure in _blocking_failures(validation_results):
        key = failure_key(failure)
        pipeline_id = failure.pipeline_id or "unknown_pipeline"
        before_ir = _pipeline_ir(patched_contract, pipeline_id)
        deterministic_candidates = [
            candidate
            for candidate in failure.candidate_remediations
            if candidate.deterministic and candidate.patch
        ]
        if key in seen_failure_keys:
            attempts.append(
                _attempt(
                    attempt_number,
                    pipeline_id,
                    key,
                    failure,
                    "LLM",
                    before_ir,
                    "ESCALATED",
                    "Convergence guard triggered: same failure tuple appeared again; continuing without another patch.",
                )
            )
            unresolved.append(failure)
            continue
        if len(deterministic_candidates) != 1:
            llm_result = _try_llm_patch(
                patched_contract,
                failure,
                pipeline_id,
                before_ir,
                attempt_number,
                key,
                llm_patch_planner,
            )
            if llm_result:
                patched_contract, attempt, applied = llm_result
                attempts.append(attempt)
                patch_applied = patch_applied or applied
                if applied:
                    continue
                unresolved.append(failure)
                continue
            else:
                attempts.append(
                    _attempt(
                        attempt_number,
                        pipeline_id,
                        key,
                        failure,
                        "LLM",
                        before_ir,
                        "ESCALATED",
                        "No deterministic or valid bounded-LLM remediation was available.",
                    )
                )
                unresolved.append(failure)
                continue

        candidate = deterministic_candidates[0]
        try:
            patched_contract = apply_ir_patch(patched_contract, pipeline_id, candidate.patch)
            after_ir = _pipeline_ir(patched_contract, pipeline_id)
            structural_results = validate_build_contract(_single_pipeline_contract(patched_contract, pipeline_id))
            if any(result.status == "FAIL" for result in structural_results):
                attempts.append(
                    _attempt(
                        attempt_number,
                        pipeline_id,
                        key,
                        failure,
                        "DETERMINISTIC",
                        before_ir,
                        "ESCALATED",
                        "Patch applied syntactically but did not pass structural validation.",
                        selected_remediation_id=candidate.remediation_id,
                        patch=candidate.patch,
                        after_ir=after_ir,
                    )
                )
                unresolved.append(failure)
                continue
            attempts.append(
                _attempt(
                    attempt_number,
                    pipeline_id,
                    key,
                    failure,
                    "DETERMINISTIC",
                    before_ir,
                    "PATCH_APPLIED",
                    "Single deterministic remediation applied.",
                    selected_remediation_id=candidate.remediation_id,
                    patch=candidate.patch,
                    after_ir=after_ir,
                )
            )
            patch_applied = True
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            attempts.append(
                _attempt(
                    attempt_number,
                    pipeline_id,
                    key,
                    failure,
                    "DETERMINISTIC",
                    before_ir,
                    "ESCALATED",
                    f"Patch could not be applied cleanly: {exc}",
                    selected_remediation_id=candidate.remediation_id,
                    patch=candidate.patch,
                )
            )
            unresolved.append(failure)

    patched_contract = _bump_contract_version(patched_contract, attempts) if patch_applied else patched_contract
    return IRRepairResult(
        contract=patched_contract,
        patch_applied=patch_applied,
        unresolved_failures=unresolved,
        repair_attempts=attempts,
        escalated_pipeline_ids={result.pipeline_id or "unknown_pipeline" for result in unresolved},
    )


def _try_llm_patch(
    contract: BuildContract,
    failure: ValidationResult,
    pipeline_id: str,
    before_ir: dict[str, Any],
    attempt_number: int,
    key: str,
    llm_patch_planner: Callable[[BuildContract, ValidationResult, dict[str, Any]], LLMIrPatchProposal] | None,
) -> tuple[BuildContract, IRRepairAttempt, bool] | None:
    if llm_patch_planner is None:
        return None
    try:
        pipeline = _pipeline_by_id(contract, pipeline_id)
        proposal = llm_patch_planner(contract, failure, pipeline)
    except Exception as exc:
        return (
            contract,
            _attempt(
                attempt_number,
                pipeline_id,
                key,
                failure,
                "LLM",
                before_ir,
                "ESCALATED",
                f"Bounded LLM patch planner failed: {exc}",
            ),
            False,
        )
    if proposal.confidence < 0.6 or not proposal.ir_patch:
        return (
            contract,
            _attempt(
                attempt_number,
                pipeline_id,
                key,
                failure,
                "LLM",
                before_ir,
                "ESCALATED",
                "Bounded LLM patch planner declined low-confidence remediation.",
                selected_remediation_id=proposal.selected_remediation_id,
                patch=proposal.ir_patch,
                llm_proposal=proposal,
            ),
            False,
        )
    try:
        patched = apply_ir_patch(contract, pipeline_id, proposal.ir_patch)
        after_ir = _pipeline_ir(patched, pipeline_id)
        structural_results = validate_build_contract(_single_pipeline_contract(patched, pipeline_id))
        if any(result.status == "FAIL" for result in structural_results):
            return (
                contract,
                _attempt(
                    attempt_number,
                    pipeline_id,
                    key,
                    failure,
                    "LLM",
                    before_ir,
                    "ESCALATED",
                    "Bounded LLM patch applied syntactically but failed structural validation.",
                    selected_remediation_id=proposal.selected_remediation_id,
                    patch=proposal.ir_patch,
                    after_ir=after_ir,
                    llm_proposal=proposal,
                ),
                False,
            )
        return (
            patched,
            _attempt(
                attempt_number,
                pipeline_id,
                key,
                failure,
                "LLM",
                before_ir,
                "PATCH_APPLIED",
                "Bounded LLM IR patch applied and structurally revalidated.",
                selected_remediation_id=proposal.selected_remediation_id,
                patch=proposal.ir_patch,
                after_ir=after_ir,
                llm_proposal=proposal,
            ),
            True,
        )
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        return (
            contract,
            _attempt(
                attempt_number,
                pipeline_id,
                key,
                failure,
                "LLM",
                before_ir,
                "ESCALATED",
                f"Bounded LLM patch could not be applied cleanly: {exc}",
                selected_remediation_id=proposal.selected_remediation_id,
                patch=proposal.ir_patch,
                llm_proposal=proposal,
            ),
            False,
        )


def apply_ir_patch(
    contract: BuildContract,
    pipeline_id: str,
    patch: list[RemediationPatchOperation],
) -> BuildContract:
    patched = contract.model_copy(deep=True)
    for operation in patch:
        _apply_patch_operation(patched, pipeline_id, operation)
    _increment_pipeline_ir_revision(patched, pipeline_id)
    return patched


def filter_publishable_contract(contract: BuildContract, escalated_pipeline_ids: set[str]) -> BuildContract:
    if not escalated_pipeline_ids:
        return contract
    publishable = [
        pipeline
        for pipeline in contract.pipelines
        if str(pipeline.get("pipeline_id") or "") not in escalated_pipeline_ids
    ]
    return contract.model_copy(update={"pipelines": publishable}, deep=True)


def _blocking_failures(results: list[ValidationResult]) -> list[ValidationResult]:
    return [
        result
        for result in results
        if result.status == "FAIL" and result.severity == ValidationSeverity.BLOCKING
    ]


def _apply_patch_operation(
    contract: BuildContract,
    pipeline_id: str,
    operation: RemediationPatchOperation,
) -> None:
    path_parts = [part for part in operation.path.strip("/").split("/") if part]
    if len(path_parts) >= 2 and path_parts[0] == "pipelines":
        target_pipeline_id = path_parts[1]
        if target_pipeline_id != pipeline_id:
            raise ValueError(f"Patch targets {target_pipeline_id}, expected {pipeline_id}")
        target: Any = _pipeline_by_id(contract, pipeline_id)
        path_parts = path_parts[2:]
    else:
        target = _pipeline_by_id(contract, pipeline_id)

    parent, leaf = _resolve_parent(target, path_parts)
    if operation.op == "add":
        if isinstance(parent, list):
            if leaf == "-":
                parent.append(copy.deepcopy(operation.value))
            else:
                parent.insert(int(leaf), copy.deepcopy(operation.value))
        elif isinstance(parent, dict):
            parent[leaf] = copy.deepcopy(operation.value)
        else:
            raise TypeError(f"Cannot add to {type(parent).__name__}")
    elif operation.op == "replace":
        if isinstance(parent, list):
            parent[int(leaf)] = copy.deepcopy(operation.value)
        elif isinstance(parent, dict):
            parent[leaf] = copy.deepcopy(operation.value)
        else:
            raise TypeError(f"Cannot replace in {type(parent).__name__}")
    elif operation.op == "remove":
        if isinstance(parent, list):
            parent.pop(int(leaf))
        elif isinstance(parent, dict):
            parent.pop(leaf, None)
        else:
            raise TypeError(f"Cannot remove from {type(parent).__name__}")
    else:
        raise ValueError(f"Unsupported IR patch operation: {operation.op}")


def _resolve_parent(target: Any, path_parts: list[str]) -> tuple[Any, str]:
    if not path_parts:
        raise ValueError("Patch path cannot be empty")
    current = target
    for part in path_parts[:-1]:
        if isinstance(current, list):
            current = current[int(part)]
        elif isinstance(current, dict):
            current = current.setdefault(part, {})
        else:
            raise TypeError(f"Cannot traverse {type(current).__name__}")
    return current, path_parts[-1]


def _pipeline_by_id(contract: BuildContract, pipeline_id: str) -> dict[str, Any]:
    for pipeline in contract.pipelines:
        if str(pipeline.get("pipeline_id") or "") == pipeline_id:
            return pipeline
    raise KeyError(f"Pipeline not found: {pipeline_id}")


def _pipeline_ir(contract: BuildContract, pipeline_id: str) -> dict[str, Any]:
    pipeline = _pipeline_by_id(contract, pipeline_id)
    ir = pipeline.get("migration_ir")
    return copy.deepcopy(ir) if isinstance(ir, dict) else {}


def _increment_pipeline_ir_revision(contract: BuildContract, pipeline_id: str) -> None:
    ir = _pipeline_by_id(contract, pipeline_id).setdefault("migration_ir", {})
    if isinstance(ir, dict):
        ir["ir_schema_version"] = str(ir.get("ir_schema_version") or "migration_ir.v2")
        ir["parent_ir_revision"] = int(ir.get("ir_revision") or 0)
        ir["ir_revision"] = int(ir.get("ir_revision") or 0) + 1


def _single_pipeline_contract(contract: BuildContract, pipeline_id: str) -> BuildContract:
    return contract.model_copy(update={"pipelines": [_pipeline_by_id(contract, pipeline_id)]}, deep=True)


def _bump_contract_version(contract: BuildContract, attempts: list[IRRepairAttempt]) -> BuildContract:
    current_number = _version_number(contract.contract_version, "contract.v")
    next_version = f"contract.v{current_number + 1}"
    history = [
        *contract.contract_history,
        {
            "contract_version": next_version,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "reason": "DETERMINISTIC_IR_PATCH",
            "parent_contract_version": contract.contract_version,
            "changed_pipeline_ids": sorted({attempt.pipeline_id for attempt in attempts if attempt.decision == "PATCH_APPLIED"}),
        },
    ]
    return contract.model_copy(
        update={"contract_version": next_version, "contract_history": history},
        deep=True,
    )


def _version_number(value: str, prefix: str) -> int:
    if value.startswith(prefix):
        try:
            return int(value.removeprefix(prefix))
        except ValueError:
            return 1
    return 1


def _attempt(
    attempt_number: int,
    pipeline_id: str,
    key: str,
    failure: ValidationResult,
    strategy: str,
    before_ir: dict[str, Any],
    decision: str,
    reason: str,
    *,
    selected_remediation_id: str | None = None,
    patch: list[RemediationPatchOperation] | None = None,
    after_ir: dict[str, Any] | None = None,
    llm_proposal: LLMIrPatchProposal | None = None,
) -> IRRepairAttempt:
    return IRRepairAttempt(
        attempt_number=attempt_number,
        pipeline_id=pipeline_id,
        failure_key=key,
        failure=failure,
        strategy=strategy,  # type: ignore[arg-type]
        selected_remediation_id=selected_remediation_id,
        patch=patch or [],
        before_ir=before_ir,
        after_ir=after_ir,
        llm_proposal=llm_proposal,
        decision=decision,  # type: ignore[arg-type]
        reason=reason,
    )
