"""Helpers for reading Agent 3 future-state brief structures."""

from __future__ import annotations

from typing import Any


def _ranked_options(brief: dict[str, Any]) -> tuple[list[dict[str, Any]], Any]:
    ranked_options = brief.get("target_options_ranked")
    if not isinstance(ranked_options, dict):
        return [], None
    options = ranked_options.get("options")
    if not isinstance(options, list):
        return [], ranked_options.get("selected_option_rank")
    dict_options = [option for option in options if isinstance(option, dict)]
    return dict_options, ranked_options.get("selected_option_rank")


def target_selection_status(brief: Any, target_config: dict[str, Any] | None = None) -> str:
    """Return approved/candidate/blocked/unknown target-selection status."""
    target_config = target_config or {}
    if target_config.get("target_platform") or target_config.get("target_stack"):
        return "approved"
    if not isinstance(brief, dict):
        return "unknown"
    if brief.get("target_platform") or brief.get("target_stack"):
        return "approved"
    options, selected_rank = _ranked_options(brief)
    if selected_rank is not None:
        return "approved"
    if options:
        top_option = sorted(options, key=lambda item: item.get("rank", 999))[0]
        if top_option.get("blocking_decision_required"):
            return "blocked_pending_hitl"
        return "candidate_recommended"
    return "unknown"


def top_ranked_target_option(brief: Any) -> dict[str, Any]:
    if not isinstance(brief, dict):
        return {}
    options, _ = _ranked_options(brief)
    if not options:
        return {}
    return sorted(options, key=lambda item: item.get("rank", 999))[0]


def selected_target_platform(brief: Any, default: str = "target platform") -> str:
    """Return the selected target platform label from Agent 3 output.

    Ranked options are recommendations, not an approved platform, unless the
    brief also provides an explicit selected rank or direct target field.
    """
    if not isinstance(brief, dict):
        return default

    direct = brief.get("target_platform") or brief.get("target_stack")
    if direct:
        return str(direct)

    options, selected_rank = _ranked_options(brief)
    if options and selected_rank is not None:
        selected = next(
            (
                option
                for option in options
                if option.get("rank") == selected_rank
            ),
            None,
        )
        if isinstance(selected, dict):
            return str(
                selected.get("option_name")
                or selected.get("platform_family")
                or default
            )

    recommended = brief.get("recommended_architecture_inputs")
    if isinstance(recommended, dict):
        value = recommended.get("target_platform") or recommended.get("target_stack")
        if value:
            return str(value)

    return default
