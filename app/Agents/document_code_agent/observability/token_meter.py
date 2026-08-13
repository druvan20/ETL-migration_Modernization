# filename: observability/token_meter.py

"""Thread-safe token usage aggregator across the run."""
from __future__ import annotations

from threading import Lock


class TokenMeter:
    """Aggregates input/output token counts across all LLM calls."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._input = 0
        self._output = 0
        self._calls = 0

    def record(self, input_tokens: int, output_tokens: int) -> None:
        with self._lock:
            self._input += input_tokens
            self._output += output_tokens
            self._calls += 1

    @property
    def totals(self) -> dict[str, int]:
        with self._lock:
            return {
                "input_tokens": self._input,
                "output_tokens": self._output,
                "llm_call_count": self._calls,
            }
