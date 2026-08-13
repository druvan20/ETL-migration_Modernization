from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.Agents.architecture_agent.nodes.persist_final_artifacts import persist_final_artifacts
from app.Agents.architecture_agent.nodes.persist_review_package import persist_review_package


def test_persist_review_package_writes_manifest_and_pending_gate(agent4_state) -> None:
    updates = persist_review_package(agent4_state)

    draft_path = Path(updates["draft_plan_path"])
    manifest_path = Path(updates["draft_review_manifest_path"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert draft_path.exists()
    assert manifest_path.exists()
    assert manifest["artifact_type"] == "agent_4_review_manifest"
    assert manifest["status"] == "pending_review"
    assert agent4_state["gate_id"] in updates["global_state"].gates


def test_persist_final_artifacts_requires_approval(agent4_state) -> None:
    agent4_state["hitl_decision"] = "rejected"

    with pytest.raises(ValueError, match="approved"):
        persist_final_artifacts(agent4_state)


def test_persist_final_artifacts_writes_final_refs(agent4_state) -> None:
    updates = persist_final_artifacts(agent4_state)

    output_paths = updates["output_paths"]
    assert Path(output_paths["adrs_ref"]).exists()
    assert Path(output_paths["migration_plan_ref"]).exists()
    assert Path(output_paths["build_spec_ref"]).exists()
    assert Path(output_paths["architecture_diagram_ref"]).exists()
    assert Path(output_paths["diagram_ref"]).exists()
    assert Path(output_paths["final_artifacts_ref"]).exists()

    manifest = json.loads(Path(output_paths["final_artifacts_ref"]).read_text(encoding="utf-8"))
    assert manifest["artifact_type"] == "agent_4_final_artifacts_manifest"
    assert manifest["final_artifacts"]["build_spec_ref"] == output_paths["build_spec_ref"]


def test_final_artifacts_include_adrs_and_architecture_diagram(agent4_state) -> None:
    updates = persist_final_artifacts(agent4_state)

    adrs = Path(updates["output_paths"]["adrs_ref"]).read_text(encoding="utf-8")
    diagram = Path(updates["output_paths"]["architecture_diagram_ref"]).read_text(encoding="utf-8")

    assert "Architecture Decision Records" in adrs
    assert diagram.startswith("flowchart")
