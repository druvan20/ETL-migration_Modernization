"""Template rendering helpers for Agent 4 artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError

from app.Agents.architecture_agent.logging_utils import get_logger

logger = get_logger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"
MIGRATION_PLAN_TEMPLATE = "migration_plan.md.j2"


def _build_environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        undefined=StrictUndefined,
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_migration_plan(context: dict[str, Any]) -> str:
    """Render the deterministic migration plan Markdown document."""
    logger.debug("Rendering migration plan from template.")
    try:
        template = _build_environment().get_template(MIGRATION_PLAN_TEMPLATE)
        rendered = template.render(**context).strip() + "\n"
    except TemplateError as exc:
        raise ValueError(f"Failed to render migration plan template: {exc}") from exc

    if not rendered.strip():
        raise ValueError("Rendered migration plan is empty.")

    logger.info("Rendered migration plan Markdown.")
    return rendered
