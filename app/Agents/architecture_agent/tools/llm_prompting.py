"""Prompt assembly and LLM response cleanup helpers for Agent 4."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any


DEFAULT_MAX_CONTEXT_CHARS = 60000


def _summarize_value(value: Any, depth: int = 0, max_items: int = 12) -> Any:
    if depth >= 4:
        if isinstance(value, Mapping):
            return {
                "_type": "object",
                "_keys": list(value.keys())[:max_items],
                "_key_count": len(value),
            }
        if isinstance(value, list):
            return {
                "_type": "list",
                "_length": len(value),
                "_sample": value[:2],
            }
        return value

    if isinstance(value, Mapping):
        summarized: dict[str, Any] = {
            key: _summarize_value(item, depth + 1, max_items)
            for key, item in list(value.items())[:max_items]
        }
        if len(value) > max_items:
            summarized["_truncated_keys"] = list(value.keys())[max_items:max_items + 20]
            summarized["_total_key_count"] = len(value)
        return summarized

    if isinstance(value, list):
        return {
            "_type": "list",
            "_length": len(value),
            "_items": [
                _summarize_value(item, depth + 1, max_items)
                for item in value[:max_items]
            ],
        }

    return value


def json_block(label: str, value: Any, max_chars: int = 12000) -> str:
    """Render a bounded JSON context block with structural summarization."""
    try:
        payload = json.dumps(value, indent=2, sort_keys=True, default=str)
    except TypeError:
        payload = str(value)
    if len(payload) > max_chars:
        summarized = _summarize_value(value)
        payload = json.dumps(summarized, indent=2, sort_keys=True, default=str)
        if len(payload) > max_chars:
            payload = payload[:max_chars] + "\n... <structural summary truncated>"
        payload = (
            "{\n"
            f'  "_context_note": "{label} was structurally summarized because the full JSON is large.",\n'
            f'  "_original_size_chars": {len(json.dumps(value, default=str))},\n'
            f'  "_summary": {payload}\n'
            "}"
        )
    return f"## {label}\n\n```json\n{payload}\n```"


def markdown_block(label: str, value: str, max_chars: int = 3500) -> str:
    """Render a bounded Markdown context block."""
    payload = value or ""
    if len(payload) > max_chars:
        payload = payload[:max_chars] + "\n... <truncated>"
    return f"## {label}\n\n{payload}"


def build_prompt(
    base_prompt: str,
    context_blocks: list[str],
    max_context_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
) -> str:
    """Join prompt and bounded context blocks."""
    prompt = "\n\n".join([base_prompt, *context_blocks])
    if len(prompt) > max_context_chars:
        prompt = prompt[:max_context_chars] + "\n\n... <context truncated>"
    return prompt


def clean_markdown_response(response: str) -> str:
    """Remove accidental outer Markdown fences from a text response."""
    cleaned = response.strip()
    if cleaned.startswith("```markdown"):
        cleaned = cleaned[len("```markdown"):].strip()
    elif cleaned.startswith("```"):
        cleaned = cleaned[len("```"):].strip()
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3].strip()
    return cleaned + "\n"


def parse_json_object_response(response: str, artifact_name: str) -> dict[str, Any]:
    """Parse a JSON object from a response that should contain JSON only."""
    cleaned = response.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[len("```json"):].strip()
    elif cleaned.startswith("```"):
        cleaned = cleaned[len("```"):].strip()
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3].strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{artifact_name} LLM response was not valid JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise ValueError(f"{artifact_name} LLM response must be a JSON object.")
    return parsed
