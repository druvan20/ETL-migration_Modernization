from __future__ import annotations

import pytest

from app.Agents.architecture_agent.nodes.hitl_review import (
    _validate_resume_payload,
    build_interrupt_payload,
    hitl_review,
)
from app.Agents.architecture_agent.nodes.prepare_regeneration import prepare_regeneration
from app.Agents.architecture_agent.nodes.route_after_critique import route_after_critique
from app.Agents.architecture_agent.nodes.route_after_hitl import route_after_hitl


def test_critique_route_approved_and_rejected(agent4_state) -> None:
    agent4_state["critique_decision"] = "approved"
    assert route_after_critique(agent4_state) == "approved"

    agent4_state["critique_decision"] = "rejected"
    assert route_after_critique(agent4_state) == "rejected"

    agent4_state["critique_decision"] = None
    with pytest.raises(ValueError, match="Unexpected"):
        route_after_critique(agent4_state)


def test_hitl_route_approved_rejected_and_paused(agent4_state) -> None:
    agent4_state["hitl_decision"] = "approved"
    assert route_after_hitl(agent4_state) == "approved"

    agent4_state["hitl_decision"] = "rejected"
    assert route_after_hitl(agent4_state) == "rejected"

    agent4_state["hitl_decision"] = None
    agent4_state["hitl_interrupt_payload"] = {"type": "agent_4_hitl_review"}
    assert route_after_hitl(agent4_state) == "paused"


def test_hitl_interrupt_payload_and_resume_validation(agent4_state) -> None:
    agent4_state["draft_plan_path"] = "draft.md"
    agent4_state["draft_review_manifest_path"] = "review.json"

    payload = build_interrupt_payload(agent4_state)
    assert payload["allowed_sections"] == [
        "phased_plan",
        "env_topology",
        "implementation_readiness",
        "diagrams",
        "safety",
    ]

    approved = _validate_resume_payload({"decision": "approved", "reviewer": "architect"})
    assert approved["affected_sections"] is None

    rejected = _validate_resume_payload(
        {
            "decision": "rejected",
            "reviewer": "architect",
            "comments": "Fix diagrams",
            "affected_sections": ["diagrams"],
            "section_feedback": {"diagrams": "Add validation node"},
        }
    )
    assert rejected["affected_sections"] == ["diagrams"]
    assert rejected["section_feedback"]["diagrams"] == "Add validation node"

    with pytest.raises(ValueError, match="reviewer"):
        _validate_resume_payload({"decision": "approved"})


def test_hitl_review_interrupt_and_resume_paths(agent4_state) -> None:
    agent4_state["draft_plan_path"] = "draft.md"
    agent4_state["draft_review_manifest_path"] = "review.json"
    agent4_state["hitl_mode"] = "interrupt_payload"

    paused = hitl_review(agent4_state)
    assert paused["hitl_decision"] is None
    assert paused["hitl_interrupt_payload"]["type"] == "agent_4_hitl_review"

    agent4_state["hitl_resume_payload"] = {"decision": "approved", "reviewer": "architect"}
    resumed = hitl_review(agent4_state)
    assert resumed["hitl_decision"] == "approved"
    assert resumed["hitl_reviewer"] == "architect"


def test_prepare_regeneration_records_rejection_feedback(agent4_state) -> None:
    agent4_state["hitl_decision"] = "rejected"
    agent4_state["hitl_reviewer"] = "architect"
    agent4_state["hitl_comments"] = "Improve implementation readiness"
    agent4_state["hitl_affected_sections"] = ["implementation_readiness"]

    updates = prepare_regeneration(agent4_state)

    assert updates["sections_to_regenerate"] == ["implementation_readiness"]
    assert updates["section_feedback"]["implementation_readiness"] == "Improve implementation readiness"
    assert updates["hitl_decision"] is None
    assert updates["review_history"][-1]["decision"] == "REWORK"
