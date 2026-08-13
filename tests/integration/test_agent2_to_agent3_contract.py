from __future__ import annotations

from app.Agents.business_analysis_agent.schemas.loaders import load_agent_input_bundle

from tests.integration.conftest import write_json, write_text


def test_agent2_specs_can_be_loaded_by_agent3(
    integration_workspace,
    agent1_analysis_report,
) -> None:
    analysis_ref = write_json(integration_workspace / "analysis" / "legacy_analysis_report.json", agent1_analysis_report)
    technical_ref = write_text(
        integration_workspace / "agent2" / "technical_spec.md",
        "# Technical Specification\n\nSource table: `claims_src`.\n",
    )
    functional_ref = write_text(
        integration_workspace / "agent2" / "functional_spec.md",
        "# Functional Specification\n\nOnly paid claims are published.\n",
    )

    bundle = load_agent_input_bundle(
        analysis_ref,
        technical_ref,
        functional_ref,
        target_config={"target_platform": "gcp"},
    )

    assert bundle.legacy_analysis_report.pipeline_id == "claims_pipeline"
    assert bundle.technical_spec_md.startswith("# Technical Specification")
    assert bundle.functional_spec_md.startswith("# Functional Specification")
    assert bundle.target_config["target_platform"] == "gcp"
