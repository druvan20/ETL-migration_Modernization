from __future__ import annotations

from app.Agents.document_code_agent.schemas.analysis_package import AnalysisPackage


def test_agent1_analysis_report_can_be_normalized_for_agent2(agent1_analysis_report) -> None:
    package = AnalysisPackage.from_raw_report(agent1_analysis_report)

    assert package.pipeline_id == "claims_pipeline"
    assert package.repository_manifest[0].file_id == "claims_sql"
    assert package.transformation_metadata[0].step_id == "step_filter_paid"
    assert package.business_rules[0].rule_id == "BR-001"
    assert package.schema_catalog[0].table == "claims_src"
