"""Local CLI HITL review node for Agent 4."""

from __future__ import annotations

from typing import Any, Callable

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State, ReviewSection

logger = get_logger(__name__)

ALLOWED_AFFECTED_SECTIONS: tuple[ReviewSection, ...] = (
    "phased_plan",
    "env_topology",
    "implementation_readiness",
    "diagrams",
    "safety",
)


def _prompt_non_empty(
    prompt: str,
    input_func: Callable[[str], str],
) -> str:
    while True:
        value = input_func(prompt).strip()
        if value:
            return value
        print("Value is required.")


def _prompt_decision(input_func: Callable[[str], str]) -> str:
    while True:
        decision = input_func("Decision [approved/rejected]: ").strip().lower()
        if decision in {"approved", "rejected"}:
            return decision
        print("Enter 'approved' or 'rejected'.")


def _parse_sections(raw_sections: str) -> list[ReviewSection]:
    sections = [
        section.strip()
        for section in raw_sections.replace(";", ",").split(",")
        if section.strip()
    ]
    invalid = [
        section for section in sections if section not in ALLOWED_AFFECTED_SECTIONS
    ]
    if invalid:
        raise ValueError(
            "Invalid affected section(s): "
            f"{', '.join(invalid)}. Allowed: {', '.join(ALLOWED_AFFECTED_SECTIONS)}."
        )
    if not sections:
        raise ValueError(
            "Rejected reviews require at least one affected section. "
            f"Allowed: {', '.join(ALLOWED_AFFECTED_SECTIONS)}."
        )
    return sections  # type: ignore[return-value]


def _prompt_sections(input_func: Callable[[str], str]) -> list[ReviewSection]:
    while True:
        raw_sections = input_func(
            "Affected sections [phased_plan, env_topology, "
            "implementation_readiness, diagrams, safety]: "
        )
        try:
            return _parse_sections(raw_sections)
        except ValueError as exc:
            print(exc)


def build_interrupt_payload(state: Agent4State) -> dict[str, Any]:
    """Build a structured review payload for non-CLI HITL integrations."""
    return {
        "type": "agent_4_hitl_review",
        "run_id": state.get("run_id"),
        "gate_id": state.get("gate_id"),
        "review_iteration": state.get("review_iteration", 0),
        "draft_plan_path": state.get("draft_plan_path"),
        "draft_review_manifest_path": state.get("draft_review_manifest_path"),
        "message": "Agent 4 draft is ready for human architecture review.",
        "allowed_sections": list(ALLOWED_AFFECTED_SECTIONS),
    }


def _validate_resume_payload(payload: object) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("HITL resume payload must be a JSON object.")
    decision = str(payload.get("decision") or "").strip().lower()
    if decision not in {"approved", "rejected"}:
        raise ValueError("HITL resume payload decision must be approved or rejected.")
    reviewer = str(payload.get("reviewer") or "").strip()
    if not reviewer:
        raise ValueError("HITL resume payload reviewer is required.")
    comments = payload.get("comments")
    affected_sections = payload.get("affected_sections")
    if decision == "rejected":
        if not str(comments or "").strip():
            raise ValueError("Rejected HITL resume payload requires comments.")
        affected_sections = _parse_sections(
            ",".join(str(section) for section in affected_sections)
            if isinstance(affected_sections, list)
            else str(affected_sections or "")
        )
    else:
        affected_sections = None
    section_feedback = payload.get("section_feedback")
    if section_feedback is not None and not isinstance(section_feedback, dict):
        raise ValueError("HITL resume payload section_feedback must be an object.")
    return {
        "decision": decision,
        "reviewer": reviewer,
        "comments": str(comments).strip() if comments else None,
        "affected_sections": affected_sections,
        "section_feedback": section_feedback or {},
    }


def hitl_review(
    state: Agent4State,
    input_func: Callable[[str], str] = input,
) -> Agent4State:
    """Collect local human review decision for a persisted draft plan."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "hitl_review"}
    with log_context(run_id=run_id, node="hitl_review"):
        logger.info("Starting hitl_review node.", extra=log_extra)
        draft_plan_path = state.get("draft_plan_path")
        review_manifest_path = state.get("draft_review_manifest_path")
        if not draft_plan_path or not review_manifest_path:
            raise ValueError(
                "HITL review requires draft_plan_path and draft_review_manifest_path."
            )

        if state.get("hitl_resume_payload"):
            payload = _validate_resume_payload(state["hitl_resume_payload"])
            return {
                "hitl_decision": payload["decision"],
                "hitl_reviewer": payload["reviewer"],
                "hitl_comments": payload["comments"],
                "hitl_affected_sections": payload["affected_sections"],
                "section_feedback": {
                    **dict(state.get("section_feedback", {})),
                    **payload["section_feedback"],
                },
            }

        if state.get("hitl_mode") == "interrupt_payload":
            payload = build_interrupt_payload(state)
            logger.info("Prepared HITL interrupt payload.", extra=log_extra)
            return {
                "hitl_interrupt_payload": payload,
                "hitl_decision": None,
            }

        print("")
        print("Agent 4 draft is ready for review.")
        print(f"Draft plan: {draft_plan_path}")
        print(f"Review manifest: {review_manifest_path}")
        print(f"Gate ID: {state.get('gate_id')}")
        print(f"Review iteration: {state.get('review_iteration', 0)}")
        print("")

        reviewer = _prompt_non_empty("Reviewer name: ", input_func)
        decision = _prompt_decision(input_func)

        comments = None
        affected_sections = None
        if decision == "rejected":
            comments = _prompt_non_empty("Rejection comments: ", input_func)
            affected_sections = _prompt_sections(input_func)

        logger.info(
            "Completed hitl_review node with decision=%s.",
            decision,
            extra=log_extra,
        )
        return {
            "hitl_decision": decision,
            "hitl_reviewer": reviewer,
            "hitl_comments": comments,
            "hitl_affected_sections": affected_sections,
        }
