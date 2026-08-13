from __future__ import annotations

from app.Agents.document_code_agent.agent import _route_after_node4


def test_route_after_node4_returns_node5_when_no_patch_targets(sample_state) -> None:
    sample_state.patch_targets = []

    assert _route_after_node4(sample_state) == "node5"


def test_route_after_node4_routes_to_node2a_for_technical_patches(sample_state) -> None:
    sample_state.patch_targets = ["node2b:dq_issues"]

    assert _route_after_node4(sample_state) == "node2a"


def test_route_after_node4_routes_to_node3a_for_functional_patches(sample_state) -> None:
    sample_state.patch_targets = ["node3b:constraints"]

    assert _route_after_node4(sample_state) == "node3a"


def test_route_after_node4_falls_through_for_unknown_patch_targets(sample_state) -> None:
    sample_state.patch_targets = ["node9:unknown"]

    assert _route_after_node4(sample_state) == "node5"
