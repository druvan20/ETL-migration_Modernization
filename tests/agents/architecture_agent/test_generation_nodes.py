from __future__ import annotations

from pathlib import Path

import pytest

from app.Agents.architecture_agent.nodes.assemble_plan import assemble_plan
from app.Agents.architecture_agent.nodes.generate_blueprint import generate_blueprint
from app.Agents.architecture_agent.nodes.generate_build_spec import generate_build_spec
from app.Agents.architecture_agent.nodes.generate_diagrams import generate_diagrams
from app.Agents.architecture_agent.nodes.generate_env_topology import generate_env_topology
from app.Agents.architecture_agent.nodes.generate_implementation_readiness import (
    generate_implementation_readiness,
)
from app.Agents.architecture_agent.nodes.generate_phased_plan import generate_phased_plan
from app.Agents.architecture_agent.nodes.generate_safety import generate_safety


def test_generate_blueprint_writes_manifest_exact_assignments(agent4_state) -> None:
    updates = generate_blueprint(agent4_state)

    assert Path(updates["blueprint_path"]).exists()
    assert updates["blueprint_llm_used"] is False
    assert {
        (item["pipeline_id"], item["job_id"])
        for item in updates["blueprint"]["job_phase_assignments"]
    } == {("pipe_1", "job_extract"), ("pipe_1", "job_transform")}


def test_generate_phased_plan_env_topology_readiness_diagrams_and_safety(agent4_state) -> None:
    phased = generate_phased_plan(agent4_state)
    agent4_state.update(phased)
    topology = generate_env_topology(agent4_state)
    agent4_state.update(topology)
    readiness = generate_implementation_readiness(agent4_state)
    agent4_state.update(readiness)
    diagrams = generate_diagrams(agent4_state)
    agent4_state.update(diagrams)
    safety = generate_safety(agent4_state)

    assert "P1: Foundation" in phased["phased_plan_body_md"]
    assert "Target Platform" in topology["env_topology_md"]
    assert "Agent 5 Backlog Seed" in readiness["implementation_readiness_md"]
    assert set(diagrams["diagrams_mermaid"]) == {
        "architecture_overview",
        "phase_P1",
        "phase_P2",
        "phase_P3",
        "phase_P4",
    }
    assert "Rollback" in safety["safety_md"]
    assert all(Path(item).exists() for item in [
        phased["phased_plan_fragment_path"],
        topology["env_topology_fragment_path"],
        readiness["implementation_readiness_fragment_path"],
        diagrams["diagrams_fragment_path"],
        safety["safety_fragment_path"],
    ])


def test_assemble_plan_builds_draft_from_generated_fragments(agent4_state) -> None:
    updates = assemble_plan(agent4_state)

    assert "Agent 4 Migration Plan Draft" in updates["migration_plan_md"]
    assert "Source References" in updates["migration_plan_md"]


def test_generate_build_spec_requires_approved_hitl(agent4_state) -> None:
    agent4_state["hitl_decision"] = "rejected"

    with pytest.raises(ValueError, match="approved HITL"):
        generate_build_spec(agent4_state)


def test_generate_build_spec_writes_agent5_handoff(agent4_state) -> None:
    updates = generate_build_spec(agent4_state)

    assert Path(updates["build_spec_path"]).exists()
    assert updates["build_spec_llm_used"] is False
    assert updates["build_spec"]["implementation_units"]
    assert updates["build_spec"]["source_refs"]["blueprint_ref"] == agent4_state["blueprint_path"]


def test_generation_nodes_use_mocked_llm_when_enabled(monkeypatch, agent4_state) -> None:
    import app.Agents.architecture_agent.nodes.generate_phased_plan as phased_module

    monkeypatch.setattr(phased_module, "_llm_phased_plan", lambda _state: "### LLM Plan\n")
    agent4_state["enable_llm_generation"] = True

    updates = phased_module.generate_phased_plan(agent4_state)

    assert updates["phased_plan_llm_used"] is True
    assert updates["phased_plan_body_md"] == "### LLM Plan\n"
