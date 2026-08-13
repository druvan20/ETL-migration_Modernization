from __future__ import annotations

import json

from app.Agents.etl_developer_agent import orchestrator_adapter
from tests.fixtures.global_state_factory import build_global_state
from tests.fixtures.sample_artifacts import write_agent5_required_inputs


def test_agent4_build_outputs_can_seed_agent5_handoff(integration_workspace) -> None:
    refs = write_agent5_required_inputs(integration_workspace)
    state = build_global_state(
        run_id="integration-agent4-agent5",
        workspace_path=integration_workspace,
        target_config={"pipeline_name": "claims_pipeline"},
        analysis_report_ref=(integration_workspace / "agent1" / "analysis.json").as_posix(),
        technical_spec_ref=(integration_workspace / "agent2" / "technical.md").as_posix(),
        functional_spec_ref=(integration_workspace / "agent2" / "functional.md").as_posix(),
        future_state_brief_ref=(integration_workspace / "agent3" / "future_state.json").as_posix(),
        **refs,
    )

    handoff_file = orchestrator_adapter._build_handoff_file(state, integration_workspace)
    handoff = json.loads(handoff_file.content.decode("utf-8"))

    assert handoff_file.filename == "agent5_orchestrator_handoff.json"
    assert handoff["upstream_refs"]["build_spec_ref"] == refs["build_spec_ref"]
    assert handoff["upstream_refs"]["migration_plan_ref"] == refs["migration_plan_ref"]
    assert handoff["pipeline_technical_mapping"][0]["target_jobs"][0]["job_id"] == "claim_fact"
    assert (integration_workspace / "output" / "context" / "agent5_orchestrator_handoff.json").is_file()
