"""Route Agent 4 after automated critique review."""

from __future__ import annotations

from typing import Literal

from app.Agents.architecture_agent.state import Agent4State


CritiqueRoute = Literal["approved", "rejected"]


def route_after_critique(state: Agent4State) -> CritiqueRoute:
    """Return the next route after the pre-HITL critique loop."""
    decision = state.get("critique_decision")
    if decision == "approved":
        return "approved"
    if decision == "rejected":
        return "rejected"
    raise ValueError(f"Unexpected critique_decision: {decision!r}")
