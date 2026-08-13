"""Prompt file loading helpers for Agent 4."""

from __future__ import annotations

from pathlib import Path

from app.Agents.architecture_agent.logging_utils import get_logger

logger = get_logger(__name__)

PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"


def load_prompt(prompt_name: str) -> str:
    """Load a prompt Markdown file by filename."""
    if not prompt_name.endswith(".md"):
        prompt_name = f"{prompt_name}.md"

    prompt_path = PROMPT_DIR / prompt_name
    try:
        prompt = prompt_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Prompt file not found: {prompt_path}") from exc
    except OSError as exc:
        raise OSError(f"Failed to read prompt file '{prompt_path}': {exc}") from exc

    if not prompt.strip():
        raise ValueError(f"Prompt file is empty: {prompt_path}")

    logger.debug("Loaded prompt file: %s.", prompt_path)
    return prompt
