from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from app.mmis_global_state import ErrorRecord, MMISGlobalState, RunStatus


class OrchestratorError(Exception):
    """Base exception for global orchestrator failures."""

    error_type = "ORCHESTRATOR_ERROR"
    recoverable = False

    def __init__(
        self,
        message: str,
        *,
        details: Optional[dict[str, Any]] = None,
        recoverable: Optional[bool] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}
        if recoverable is not None:
            self.recoverable = recoverable



class AgentReviewPending(Exception):
    """Raised by an agent adapter when an internal review gate should pause globally."""

    def __init__(
        self,
        *,
        agent_name: str,
        gate_id: str,
        review_phase: str | None = None,
        draft_plan_path: str | None = None,
        draft_review_manifest_path: str | None = None,
        allowed_sections: list[str] | None = None,
        checkpoint_path: str | None = None,
        message: str | None = None,
    ) -> None:
        super().__init__(message or f"{agent_name} is waiting for internal review")
        self.agent_name = agent_name
        self.gate_id = gate_id
        self.review_phase = review_phase
        self.draft_plan_path = draft_plan_path
        self.draft_review_manifest_path = draft_review_manifest_path
        self.allowed_sections = allowed_sections or []
        self.checkpoint_path = checkpoint_path
        self.message = str(self)
class MissingArtifactRefError(OrchestratorError):
    """Raised when a downstream node needs an artifact ref that is absent."""

    error_type = "MISSING_ARTIFACT_REF"
    recoverable = True

    def __init__(self, artifact_ref: str, required_by: str) -> None:
        super().__init__(
            f"Missing required artifact reference '{artifact_ref}' for {required_by}",
            details={"artifact_ref": artifact_ref, "required_by": required_by},
        )


class UnauthorizedArtifactRefUpdateError(OrchestratorError):
    """Raised when a node updates artifact refs owned by another node."""

    error_type = "UNAUTHORIZED_ARTIFACT_REF_UPDATE"
    recoverable = True

    def __init__(
        self,
        *,
        owner_node: str,
        artifact_refs: list[str],
        allowed_refs: list[str],
    ) -> None:
        refs = ", ".join(artifact_refs)
        super().__init__(
            f"Node '{owner_node}' updated artifact refs it does not own: {refs}",
            details={
                "owner_node": owner_node,
                "artifact_refs": artifact_refs,
                "allowed_refs": allowed_refs,
            },
        )


class UnauthorizedGlobalStateUpdateError(OrchestratorError):
    """Raised when a node mutates orchestrator-owned global state fields."""

    error_type = "UNAUTHORIZED_GLOBAL_STATE_UPDATE"
    recoverable = True

    def __init__(
        self,
        *,
        owner_node: str,
        fields: list[str],
    ) -> None:
        field_names = ", ".join(fields)
        super().__init__(
            f"Node '{owner_node}' updated orchestrator-owned state fields: {field_names}",
            details={"owner_node": owner_node, "fields": fields},
        )


class InvalidGateDecisionError(OrchestratorError):
    """Raised when a HITL decision cannot be routed safely."""

    error_type = "INVALID_GATE_DECISION"
    recoverable = True

    def __init__(self, gate_id: str, reason: str) -> None:
        super().__init__(
            f"Invalid decision for gate '{gate_id}': {reason}",
            details={"gate_id": gate_id, "reason": reason},
        )


class MaxRetryExceededError(OrchestratorError):
    """Raised when a node exceeds its configured retry limit."""

    error_type = "MAX_RETRY_EXCEEDED"
    recoverable = False

    def __init__(self, node_name: str, retry_count: int, max_retries: int) -> None:
        super().__init__(
            f"Node '{node_name}' exceeded retry limit ({retry_count}/{max_retries})",
            details={
                "node_name": node_name,
                "retry_count": retry_count,
                "max_retries": max_retries,
            },
        )


class AgentExecutionError(OrchestratorError):
    """Raised when an agent node fails during execution."""

    error_type = "AGENT_EXECUTION_FAILED"
    recoverable = False

    def __init__(
        self,
        agent_name: str,
        message: str,
        *,
        original_error: Optional[BaseException] = None,
    ) -> None:
        details: dict[str, Any] = {"agent_name": agent_name}
        if original_error is not None:
            details["original_error_type"] = type(original_error).__name__
            details["original_error"] = str(original_error)
        super().__init__(
            f"Agent '{agent_name}' failed: {message}",
            details=details,
        )


def require_artifact_ref(
    state: MMISGlobalState,
    artifact_ref: str,
    required_by: str,
) -> str:
    """Return an artifact ref or raise a structured missing-ref error."""

    value = getattr(state, artifact_ref, None)
    if not value:
        raise MissingArtifactRefError(artifact_ref, required_by)
    return value


def ensure_retry_allowed(
    node_name: str,
    retry_count: int,
    max_retries: int,
) -> None:
    """Raise when retry_count is beyond the configured limit."""

    if retry_count > max_retries:
        raise MaxRetryExceededError(node_name, retry_count, max_retries)


def record_error(
    state: MMISGlobalState,
    error: BaseException,
    *,
    node_name: Optional[str] = None,
    mark_failed: bool = True,
) -> MMISGlobalState:
    """Append an ErrorRecord to state and optionally mark the run as failed."""

    if isinstance(error, OrchestratorError):
        error_type = error.error_type
        message = error.message
        recoverable = error.recoverable
        details = error.details
    else:
        error_type = type(error).__name__
        message = str(error)
        recoverable = False
        details = {}

    state.errors.append(
        ErrorRecord(
            error_type=error_type,
            message=message,
            node_name=node_name,
            recoverable=recoverable,
            timestamp=_utc_now(),
            details=details,
        ),
    )

    if mark_failed and not recoverable:
        state.status = RunStatus.FAILED
    elif mark_failed and recoverable:
        state.status = RunStatus.BLOCKED

    return state


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
