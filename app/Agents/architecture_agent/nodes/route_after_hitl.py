"""Route Agent 4 execution after HITL review."""

from __future__ import annotations

from typing import Literal

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State

logger = get_logger(__name__)

ReviewRoute = Literal["approved", "rejected", "paused"]


def route_after_hitl(state: Agent4State) -> ReviewRoute:
    """Return the next route after HITL review."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "route_after_hitl"}
    with log_context(run_id=run_id, node="route_after_hitl"):
        decision = state.get("hitl_decision")
        if state.get("hitl_interrupt_payload") and decision is None:
            logger.info("Routing after HITL interrupt payload=paused.", extra=log_extra)
            return "paused"
        if decision not in {"approved", "rejected"}:
            raise ValueError(
                "Invalid or missing HITL decision. Expected 'approved' or 'rejected'."
            )

        logger.info("Routing after HITL decision=%s.", decision, extra=log_extra)
        return decision
