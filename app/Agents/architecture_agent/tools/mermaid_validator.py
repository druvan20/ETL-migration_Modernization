"""Lightweight Mermaid diagram validator for Agent 4."""

from __future__ import annotations

from app.Agents.architecture_agent.logging_utils import get_logger

logger = get_logger(__name__)

ACCEPTED_MERMAID_PREFIXES = (
    "flowchart",
    "graph",
    "sequenceDiagram",
    "stateDiagram-v2",
)


def _strip_markdown_fence(diagram_str: str) -> str:
    stripped = diagram_str.strip()
    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()
    if len(lines) < 3 or not lines[-1].strip().startswith("```"):
        raise ValueError("Mermaid diagram has an unclosed Markdown code fence.")

    return "\n".join(lines[1:-1]).strip()


def validate_mermaid(diagram_str: str) -> str:
    """Validate basic Mermaid shape and return normalized diagram text."""
    logger.debug("Validating Mermaid diagram.")
    if not isinstance(diagram_str, str):
        raise ValueError("Mermaid diagram must be a string.")

    diagram = _strip_markdown_fence(diagram_str)
    if not diagram:
        raise ValueError("Mermaid diagram must not be empty.")

    first_line = diagram.splitlines()[0].strip()
    if not first_line.startswith(ACCEPTED_MERMAID_PREFIXES):
        expected = ", ".join(ACCEPTED_MERMAID_PREFIXES)
        raise ValueError(
            "Mermaid diagram must start with an accepted diagram type. "
            f"Expected one of: {expected}. Found: {first_line or 'empty'}."
        )

    logger.info("Validated Mermaid diagram starting with: %s.", first_line)
    return diagram
