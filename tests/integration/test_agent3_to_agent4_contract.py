from __future__ import annotations

from app.Agents.architecture_agent.nodes.load_inputs import load_inputs

from tests.integration.conftest import write_json


def test_agent3_future_state_brief_can_be_loaded_by_agent4(
    integration_workspace,
    agent1_analysis_report,
    agent2_technical_spec,
    agent2_functional_spec,
    agent3_future_state_brief,
) -> None:
    artifact_dir = integration_workspace / "agent4"
    manifest_ref = write_json(
        artifact_dir / "manifest.json",
        {
            "pipelines": [
                {
                    "pipeline_id": "claims_pipeline",
                    "jobs": [{"job_id": "claim_fact", "source_refs": ["jobs/claims.sql"]}],
                }
            ]
        },
    )
    analysis_ref = write_json(artifact_dir / "analysis.json", agent1_analysis_report)
    technical_ref = write_json(artifact_dir / "technical.json", agent2_technical_spec)
    functional_ref = write_json(artifact_dir / "functional.json", agent2_functional_spec)
    brief_ref = write_json(artifact_dir / "future_state_brief.json", agent3_future_state_brief)

    loaded = load_inputs(
        {
            "run_id": "integration-agent3-agent4",
            "artifact_dir": artifact_dir.as_posix(),
            "manifest_ref": manifest_ref.as_posix(),
            "analysis_report_ref": analysis_ref.as_posix(),
            "technical_spec_ref": technical_ref.as_posix(),
            "functional_spec_ref": functional_ref.as_posix(),
            "future_state_brief_ref": brief_ref.as_posix(),
        }
    )

    assert loaded["future_state_brief"]["target_services"]
    assert loaded["canonical_inputs"]["future_state_ranked_options"][0]["target_platform"] == "gcp"
    assert loaded["technical_spec"]["schema_definitions"]
    assert loaded["functional_spec"]["acceptance_criteria"]
