"""Shared LLM invocation wrapper for Agent 4."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger

logger = get_logger(__name__)

DEFAULT_MODEL = "gpt-5.4-mini"
TRANSIENT_ERROR_NAMES = {
    "APIConnectionError",
    "APITimeoutError",
    "InternalServerError",
    "RateLimitError",
}


def _load_openai_client() -> Any:
    try:
        from openai import OpenAI
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "OpenAI package is not installed. Build and run the Docker image with "
            "project requirements installed before making LLM calls."
        ) from exc

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is not configured. Pass it with Docker --env-file .env."
        )

    return OpenAI()


def _schema_format(schema: Mapping[str, Any]) -> dict[str, Any]:
    schema_body = schema.get("schema", schema)
    schema_name = str(schema.get("name", "agent4_response"))[:64]
    response_format: dict[str, Any] = {
        "type": "json_schema",
        "name": schema_name,
        "schema": schema_body,
        "strict": True,
    }
    if schema.get("description"):
        response_format["description"] = str(schema["description"])
    return response_format


def _extract_text_response(response: Any) -> str:
    output_text = getattr(response, "output_text", None)
    if output_text:
        return output_text

    if isinstance(response, Mapping) and response.get("output_text"):
        return str(response["output_text"])

    return str(response)


def _parse_json_response(raw_response: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw_response)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM response was not valid JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ValueError("LLM structured response must be a JSON object.")
    return parsed


def _set_trace_context(trace_context: Mapping[str, Any] | None) -> None:
    if not trace_context:
        return

    try:
        from app.observability.tracing import set_span_attributes
    except Exception:
        logger.debug("Tracing helper import failed; skipping trace context propagation.")
        return

    set_span_attributes(
        **{f"trace_context.{key}": value for key, value in trace_context.items()}
    )


def _is_transient_error(exc: Exception) -> bool:
    return exc.__class__.__name__ in TRANSIENT_ERROR_NAMES


def _invoke_openai(
    prompt: str,
    schema: Mapping[str, Any] | None,
    temperature: float | None,
    model: str | None,
    reasoning_effort: str | None,
) -> str:
    client = _load_openai_client()
    request: dict[str, Any] = {
        "model": model or os.getenv("AGENT4_LLM_MODEL", DEFAULT_MODEL),
        "input": prompt,
    }
    if temperature is not None:
        request["temperature"] = temperature
    if reasoning_effort:
        request["reasoning"] = {"effort": reasoning_effort}
    if schema is not None:
        request["text"] = {"format": _schema_format(schema)}

    response = client.responses.create(**request)
    return _extract_text_response(response)


def invoke_llm(
    prompt: str,
    schema: Mapping[str, Any] | None = None,
    trace_context: Mapping[str, Any] | None = None,
    temperature: float | None = None,
    model: str | None = None,
    reasoning_effort: str | None = None,
) -> str | dict[str, Any]:
    """Invoke the configured LLM and return text or structured JSON."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("LLM prompt must be a non-empty string.")
    if temperature is not None and (temperature < 0 or temperature > 2):
        raise ValueError("LLM temperature must be between 0 and 2.")

    _set_trace_context(trace_context)
    logger.info(
        "Invoking LLM model=%s schema=%s temperature=%s reasoning_effort=%s.",
        model or os.getenv("AGENT4_LLM_MODEL", DEFAULT_MODEL),
        schema is not None,
        temperature,
        reasoning_effort,
    )

    max_attempts = int(os.getenv("AGENT4_LLM_MAX_ATTEMPTS", "3"))
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            raw_response = _invoke_openai(
                prompt,
                schema,
                temperature,
                model,
                reasoning_effort,
            )
            if schema is not None:
                response = _parse_json_response(raw_response)
                logger.info("Completed structured LLM invocation.")
                return response

            logger.info("Completed text LLM invocation.")
            return raw_response
        except Exception as exc:
            last_error = exc
            if attempt >= max_attempts or not _is_transient_error(exc):
                logger.error("LLM invocation failed on attempt %s: %s.", attempt, exc)
                raise

            sleep_seconds = min(2 ** (attempt - 1), 8)
            logger.warning(
                "Transient LLM failure on attempt %s/%s: %s. Retrying in %ss.",
                attempt,
                max_attempts,
                exc,
                sleep_seconds,
            )
            time.sleep(sleep_seconds)

    raise RuntimeError(f"LLM invocation failed: {last_error}")
