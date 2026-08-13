# filename: errors.py

"""Structured exceptions for Agent 2.

All errors carry enough metadata for the orchestrator and trace system to
reason about failure mode without having to parse messages.
"""
from __future__ import annotations

from typing import Any


class DocumentCodeAgentError(Exception):
    """Base class for all Agent 2 errors."""

    def __init__(self, message: str, **context: Any) -> None:
        super().__init__(message)
        self.context = context

    def to_dict(self) -> dict[str, Any]:
        return {"error": type(self).__name__, "message": str(self), "context": self.context}


class StructuredValidationError(DocumentCodeAgentError):
    """Raised by Node 1 when the Legacy Analysis Package is incomplete or malformed."""

    def __init__(self, missing_fields: list[str], malformed_fields: list[str] | None = None) -> None:
        super().__init__(
            "Legacy Analysis Package failed schema validation",
            missing_fields=missing_fields,
            malformed_fields=malformed_fields or [],
        )
        self.missing_fields = missing_fields
        self.malformed_fields = malformed_fields or []


class LLMCallError(DocumentCodeAgentError):
    """Raised when an OpenAI call fails after exhausting retries."""

    def __init__(self, function_name: str, attempts: int, last_error: str) -> None:
        super().__init__(
            f"LLM call '{function_name}' failed after {attempts} attempts",
            function_name=function_name,
            attempts=attempts,
            last_error=last_error,
        )


class CrossValidationError(DocumentCodeAgentError):
    """Raised when Node 4 exhausts patch attempts."""

    def __init__(
        self,
        failed_checks: list[str],
        exhausted_patches: list[str] | None = None,
        check_details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(
            "Cross-validation failed after maximum patch attempts",
            failed_checks=failed_checks,
            exhausted_patches=exhausted_patches or [],
            check_details=check_details or [],
        )


class OutputSerializationError(DocumentCodeAgentError):
    """Raised when Node 5 cannot serialise an output artifact."""

    def __init__(self, artifact: str, reason: str) -> None:
        super().__init__(
            f"Failed to serialise {artifact}: {reason}",
            artifact=artifact,
            reason=reason,
        )
