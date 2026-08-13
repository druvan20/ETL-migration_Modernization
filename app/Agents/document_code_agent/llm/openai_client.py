# filename: llm/openai_client.py

"""Thin OpenAI wrapper with retry, JSON-mode enforcement, schema validation,
and structured tracing.

Two public entry points:

  - ``call_json(...)``            — returns parsed dict (back-compat)
  - ``call_validated(...)``       — returns a validated Pydantic instance;
                                    re-prompts the model on validation failure
                                    with the validator's error attached so the
                                    LLM can self-correct.
"""
from __future__ import annotations

import json
from typing import Any, TypeVar

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI, RateLimitError
from pydantic import BaseModel, ValidationError
from tenacity import (
    RetryError,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..config import settings
from ..errors import LLMCallError
from ..observability.tracer import get_tracer
from ..observability.token_meter import TokenMeter

TModel = TypeVar("TModel", bound=BaseModel)


class OpenAIClient:
    """JSON-only chat completion client with retry, validation, and tracing."""

    def __init__(
        self,
        api_key: str | None = None,
        token_meter: TokenMeter | None = None,
    ) -> None:
        key = api_key or settings.openai_api_key
        if not key:
            raise RuntimeError("OPENAI_API_KEY is not set in the environment.")
        self._client = OpenAI(api_key=key, base_url=settings.openai_base_url)
        self.token_meter = token_meter or TokenMeter()

    # ===================================================================== #
    # PUBLIC — raw JSON (back-compat)                                       #
    # ===================================================================== #
    def call_json(
        self,
        function_name: str,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        """Run a chat completion and return parsed JSON (no schema validation)."""
        chosen_model = model or settings.openai_model_heavy
        chosen_temp = (
            settings.openai_temperature_default if temperature is None else temperature
        )
        tracer = get_tracer()

        with tracer.span(
            f"llm.{function_name}",
            model=chosen_model,
            temperature=chosen_temp,
            mode="raw_json",
        ):
            content = self._chat_with_retry(
                function_name=function_name,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                model=chosen_model,
                temperature=chosen_temp,
            )
            try:
                return json.loads(content)
            except json.JSONDecodeError as exc:
                tracer.event(
                    "llm.json_parse_error",
                    function_name=function_name,
                    raw_preview=content[:500],
                )
                raise LLMCallError(
                    function_name=function_name,
                    attempts=settings.llm_retries,
                    last_error=f"JSON parse error: {exc}",
                ) from exc

    # ===================================================================== #
    # PUBLIC — validated against a Pydantic model                           #
    # ===================================================================== #
    def call_validated(
        self,
        function_name: str,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        model: str | None = None,
        temperature: float | None = None,
        max_validation_retries: int = 2,
    ) -> TModel:
        """Run a chat completion and validate against ``response_model``.

        If parsing or Pydantic validation fails, re-prompt the model with the
        offending payload and the validator's error message attached, up to
        ``max_validation_retries`` times. Transport-level retries (timeouts,
        rate limits) are handled separately by ``_chat_with_retry``.
        """
        chosen_model = model or settings.openai_model_heavy
        chosen_temp = (
            settings.openai_temperature_default if temperature is None else temperature
        )
        tracer = get_tracer()

        current_user_prompt = user_prompt
        last_error: str | None = None

        with tracer.span(
            f"llm.{function_name}",
            model=chosen_model,
            temperature=chosen_temp,
            mode="validated",
            target_model=response_model.__name__,
        ):
            for attempt in range(1, max_validation_retries + 2):  # initial + retries
                content = self._chat_with_retry(
                    function_name=function_name,
                    system_prompt=system_prompt,
                    user_prompt=current_user_prompt,
                    model=chosen_model,
                    temperature=chosen_temp,
                )

                # ---- parse ----
                try:
                    payload = json.loads(content)
                except json.JSONDecodeError as exc:
                    last_error = f"JSON parse error: {exc}"
                    tracer.event(
                        "llm.validation_retry",
                        function_name=function_name,
                        attempt=attempt,
                        reason="json_parse_error",
                        raw_preview=content[:500],
                    )
                    current_user_prompt = self._build_correction_prompt(
                        original_user_prompt=user_prompt,
                        bad_payload=content,
                        error_message=last_error,
                        response_model=response_model,
                    )
                    continue

                # ---- validate ----
                try:
                    instance = response_model.model_validate(payload)
                    tracer.event(
                        "llm.validation_passed",
                        function_name=function_name,
                        attempt=attempt,
                    )
                    return instance
                except ValidationError as exc:
                    last_error = exc.json(include_url=False)
                    tracer.event(
                        "llm.validation_retry",
                        function_name=function_name,
                        attempt=attempt,
                        reason="schema_validation_failed",
                        validation_error=last_error,
                    )
                    current_user_prompt = self._build_correction_prompt(
                        original_user_prompt=user_prompt,
                        bad_payload=json.dumps(payload, default=str),
                        error_message=last_error,
                        response_model=response_model,
                    )

            tracer.event(
                "llm.validation_exhausted",
                function_name=function_name,
                attempts=max_validation_retries + 1,
                last_error=last_error,
            )
            raise LLMCallError(
                function_name=function_name,
                attempts=max_validation_retries + 1,
                last_error=last_error or "unknown validation failure",
            )

    # ===================================================================== #
    # INTERNAL                                                              #
    # ===================================================================== #
    def _chat_with_retry(
        self,
        function_name: str,
        system_prompt: str,
        user_prompt: str,
        model: str,
        temperature: float,
    ) -> str:
        """Single chat completion with transport-level retry. Returns raw content."""
        try:
            content, usage = self._invoke_with_retry(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                model=model,
                temperature=temperature,
            )
        except RetryError as exc:
            last = exc.last_attempt.exception()
            get_tracer().event(
                "llm.failure",
                function_name=function_name,
                error=str(last),
            )
            raise LLMCallError(
                function_name=function_name,
                attempts=settings.llm_retries,
                last_error=str(last),
            ) from exc

        self.token_meter.record(
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
        )
        get_tracer().event(
            "llm.success",
            function_name=function_name,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
        )
        return content

    def _invoke_with_retry(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str,
        temperature: float,
    ) -> tuple[str, dict[str, int]]:
        @retry(
            reraise=True,
            stop=stop_after_attempt(settings.llm_retries),
            wait=wait_exponential(multiplier=1, min=2, max=20),
            retry=retry_if_exception_type(
                (APIConnectionError, APIError, APITimeoutError, RateLimitError)
            ),
        )
        def _do_call() -> tuple[str, dict[str, int]]:
            request_payload: dict[str, Any] = {
                "model": model,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            if self._supports_custom_temperature(model, temperature):
                request_payload["temperature"] = temperature

            resp = self._client.chat.completions.create(**request_payload)
            content = resp.choices[0].message.content or "{}"
            usage = {
                "prompt_tokens": getattr(resp.usage, "prompt_tokens", 0) or 0,
                "completion_tokens": getattr(resp.usage, "completion_tokens", 0) or 0,
            }
            return content, usage

        return _do_call()

    @staticmethod
    def _supports_custom_temperature(model: str, temperature: float | None) -> bool:
        """Return whether to send temperature for this model/API path.

        GPT-5 family models on the current Chat Completions compatibility path
        only accept their default temperature. Omitting the parameter lets node
        code keep passing historical 0.1 values without breaking newer models.
        """
        if temperature is None:
            return False
        if model.lower().startswith("gpt-5"):
            return temperature == 1
        return True

    @staticmethod
    def _build_correction_prompt(
        original_user_prompt: str,
        bad_payload: str,
        error_message: str,
        response_model: type[BaseModel],
    ) -> str:
        """Compose a corrective user prompt with the validator's error attached."""
        try:
            schema = json.dumps(response_model.model_json_schema(), indent=2)
        except Exception:  # noqa: BLE001
            schema = response_model.__name__

        return (
            "Your previous response did not satisfy the required schema. "
            "Re-emit ONLY valid JSON that conforms exactly to the schema below. "
            "Do not include explanatory text outside JSON.\n\n"
            f"---- VALIDATION ERROR ----\n{error_message}\n\n"
            f"---- INVALID PAYLOAD ----\n{bad_payload}\n\n"
            f"---- REQUIRED SCHEMA ({response_model.__name__}) ----\n{schema}\n\n"
            f"---- ORIGINAL TASK ----\n{original_user_prompt}\n"
        )


_client_singleton: OpenAIClient | None = None


def get_openai_client() -> OpenAIClient:
    global _client_singleton
    if _client_singleton is None:
        _client_singleton = OpenAIClient()
    return _client_singleton


def reset_openai_client() -> None:
    """For tests only — drop the singleton so a fresh client is built next call."""
    global _client_singleton
    _client_singleton = None
