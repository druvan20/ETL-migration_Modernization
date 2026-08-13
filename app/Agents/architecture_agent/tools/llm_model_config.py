"""Task-specific LLM model routing for Agent 4."""

from __future__ import annotations

import os
from dataclasses import dataclass
from collections.abc import Mapping
from typing import Any


@dataclass(frozen=True)
class LLMTaskConfig:
    """Model settings for one Agent 4 LLM task."""

    task_name: str
    model: str
    reasoning_effort: str | None = None
    temperature: float | None = None


TASK_MODEL_DEFAULTS: dict[str, LLMTaskConfig] = {
    "blueprint": LLMTaskConfig("blueprint", "gpt-5.5", "high"),
    "phased_plan": LLMTaskConfig("phased_plan", "gpt-5.5", "medium"),
    "env_topology": LLMTaskConfig("env_topology", "gpt-5.5", "medium"),
    "implementation_readiness": LLMTaskConfig(
        "implementation_readiness",
        "gpt-5.5",
        "high",
    ),
    "diagrams": LLMTaskConfig("diagrams", "gpt-5.5", "medium"),
    "safety": LLMTaskConfig("safety", "gpt-5.5", "high"),
    "architecture_reasoning": LLMTaskConfig(
        "architecture_reasoning",
        "gpt-5.5",
        "high",
    ),
    "critique_review": LLMTaskConfig("critique_review", "gpt-5.5", "high"),
    "build_spec": LLMTaskConfig("build_spec", "gpt-5.5", "medium"),
    "default": LLMTaskConfig("default", "gpt-5.4-mini", "medium"),
}


def _env_name(task_name: str, suffix: str) -> str:
    normalized = "".join(
        char if char.isalnum() else "_"
        for char in task_name.upper()
    )
    return f"AGENT4_{normalized}_{suffix}"


def get_llm_task_config(task_name: str) -> LLMTaskConfig:
    """Return the configured model profile for an Agent 4 LLM task."""
    default = TASK_MODEL_DEFAULTS.get(task_name, TASK_MODEL_DEFAULTS["default"])
    model = os.getenv(_env_name(task_name, "MODEL"), default.model)
    reasoning_effort = os.getenv(
        _env_name(task_name, "REASONING_EFFORT"),
        default.reasoning_effort or "",
    ) or None
    temperature_raw = os.getenv(_env_name(task_name, "TEMPERATURE"))
    temperature = default.temperature
    if temperature_raw not in (None, ""):
        temperature = float(temperature_raw)

    return LLMTaskConfig(
        task_name=task_name,
        model=model,
        reasoning_effort=reasoning_effort,
        temperature=temperature,
    )


def task_config_payload(config: LLMTaskConfig) -> dict[str, Any]:
    """Return a JSON-safe task config payload."""
    return {
        "model": config.model,
        "reasoning_effort": config.reasoning_effort,
        "temperature": config.temperature,
    }


def record_llm_task_config(
    state: Mapping[str, Any],
    task_name: str,
) -> dict[str, dict[str, Any]]:
    """Return merged LLM task config metadata for graph state."""
    config = get_llm_task_config(task_name)
    task_configs = dict(state.get("llm_task_configs", {}))
    task_configs[task_name] = task_config_payload(config)
    return task_configs
