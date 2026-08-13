# filename: tests/test_real_world_agent1_fixture.py

"""End-to-end Agent 2 run against a production-like Agent 1 output fixture."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from document_code_agent.agent import run_document_code_agent
from document_code_agent.llm.openai_client import reset_openai_client
from document_code_agent.schemas.migration_context import AgentPhaseStatus
from document_code_agent.observability.token_meter import TokenMeter

FIXTURE = (
    Path(__file__).parent
    / "fixtures"
    / "agent1_real_world_claims_eligibility_report.json"
)


def _fake_claims_call_json(
    self,
    function_name: str,
    system_prompt: str,
    user_prompt: str,
    model=None,
    temperature=None,
):
    """Schema-compliant deterministic responses for the claims fixture."""
    if function_name == "generate_transformation_pseudocode":
        return {
            "pseudocode": [
                {
                    "step_id": "step_001",
                    "language": "pseudocode",
                    "code": (
                        "READ ods.claim_header and ods.claim_line for the batch window\n"
                        "FILTER claim_status IN ('APPROVED', 'PENDING')\n"
                        "WRITE staging.claims_raw"
                    ),
                    "notes": None,
                    "confidence": "High",
                },
                {
                    "step_id": "step_002",
                    "language": "pseudocode",
                    "code": (
                        "JOIN staging.claims_raw to ref.member_eligibility by member_id\n"
                        "FILTER service_dt inside active eligibility period\n"
                        "WRITE staging.claims_eligible"
                    ),
                    "notes": None,
                    "confidence": "High",
                },
                {
                    "step_id": "step_003",
                    "language": "pseudocode",
                    "code": (
                        "GROUP staging.claims_eligible by provider, service month, and line of business\n"
                        "CALCULATE SUM(allowed_amount) and COUNT(DISTINCT claim_id)\n"
                        "WRITE staging.provider_monthly_claims"
                    ),
                    "notes": None,
                    "confidence": "High",
                },
                {
                    "step_id": "step_004",
                    "language": "pseudocode",
                    "code": (
                        "JOIN staging.claims_eligible to ref.provider_history by provider_id\n"
                        "CALCULATE risk_score using diagnosis category, allowed amount band, and denial history\n"
                        "WRITE staging.claims_scored"
                    ),
                    "notes": "Detected row_by_row_iteration anti-pattern.",
                    "confidence": "Medium",
                },
                {
                    "step_id": "step_005",
                    "language": "pseudocode",
                    "code": (
                        "LOAD staging.claims_scored and staging.provider_monthly_claims\n"
                        "WRITE mart.claims_adjudication"
                    ),
                    "notes": "Truncate-reload pattern requires recovery review.",
                    "confidence": "High",
                },
            ]
        }
    if function_name == "identify_dq_issues":
        return {
            "dq_issues": [
                {
                    "issue_id": "DQ-001",
                    "severity": "High",
                    "location": "step_002",
                    "description": "Claims outside active eligibility windows are rejected.",
                    "recommendation": "Persist reject counts and reason codes for reconciliation.",
                },
                {
                    "issue_id": "DQ-002",
                    "severity": "High",
                    "location": "step_004",
                    "description": "Risk scoring uses row-by-row processing.",
                    "recommendation": "Redesign scoring as vectorised/distributed transformations.",
                },
            ]
        }
    if function_name == "extract_error_handling_patterns":
        return {
            "error_patterns": [
                {
                    "pattern_id": "EH-001",
                    "location": "plsql/member_eligibility_pkg.pks",
                    "behaviour": "Writes exception details to audit.claims_etl_error_log.",
                    "risk": "Errors must be mapped to target monitoring and alerting.",
                },
                {
                    "pattern_id": "EH-002",
                    "location": "shell/load_adjudication_mart.sh",
                    "behaviour": "Stops load on failed database command.",
                    "risk": "Truncate-reload recovery needs explicit rollback design.",
                },
            ]
        }
    if function_name == "generate_executive_summary":
        return {
            "pipeline_name": "Claims Eligibility and Adjudication Pipeline",
            "summary": "Daily claims data is extracted, eligibility-checked, scored, and loaded into an adjudication mart.",
            "business_purpose": "The pipeline supports claims adjudication reporting and provider exposure analysis.",
            "primary_consumers": [],
        }
    if function_name == "generate_data_flow_narrative":
        return {
            "narrative": "Each daily run extracts claims, applies eligibility rules, creates provider rollups, scores claim risk, and loads the adjudication mart.",
            "steps": [
                "Extract approved and pending claims for the batch window.",
                "Keep claims inside active member coverage windows.",
                "Aggregate provider monthly exposure.",
                "Score eligible claims for risk.",
                "Load the adjudication mart.",
            ],
        }
    if function_name == "generate_mermaid_diagrams":
        return {
            "diagrams": [
                {
                    "diagram_type": "flowchart",
                    "mermaid_source": (
                        "flowchart LR\n"
                        "  A[ods.claim_header] --> C[staging.claims_raw]\n"
                        "  B[ods.claim_line] --> C\n"
                        "  C --> D[staging.claims_eligible]\n"
                        "  D --> E[staging.claims_scored]\n"
                        "  E --> F[mart.claims_adjudication]"
                    ),
                },
                {
                    "diagram_type": "sequence",
                    "mermaid_source": (
                        "sequenceDiagram\n"
                        "  participant Raw as staging.claims_raw\n"
                        "  participant Eligible as staging.claims_eligible\n"
                        "  participant Mart as mart.claims_adjudication\n"
                        "  Raw->>Eligible: eligibility check\n"
                        "  Eligible->>Mart: scored load"
                    ),
                },
            ]
        }
    if function_name == "build_business_glossary":
        return {
            "glossary": [
                {
                    "term": "Claim",
                    "definition": "A submitted healthcare service request for adjudication.",
                    "related_columns": ["claim_id"],
                },
                {
                    "term": "Eligibility",
                    "definition": "Whether a member has active coverage for the service date.",
                    "related_columns": ["eligibility_status"],
                },
            ]
        }
    if function_name == "extract_business_constraints":
        return {
            "constraints": [
                {
                    "constraint_id": f"BC-{idx:03d}",
                    "business_rule_id": f"br_{idx:03d}",
                    "description": desc,
                    "origin": None,
                    "origin_source_ref": source_ref,
                    "migration_note": note,
                    "priority": priority,
                    "evidence_status": "source_backed",
                }
                for idx, (desc, source_ref, priority, note) in enumerate(
                    [
                        (
                            "Only approved or pending claims are included.",
                            "sql/extract_claims.sql#L41",
                            "High",
                            "Preserve claim status filtering.",
                        ),
                        (
                            "Claims must be inside active coverage windows.",
                            "plsql/member_eligibility_pkg.pks#L118-L142",
                            "High",
                            "Preserve eligibility window logic.",
                        ),
                        (
                            "Provider monthly exposure is aggregated by amount and claim count.",
                            "plsql/member_eligibility_pkg.pks#L211-L250",
                            "High",
                            "Preserve rollup grain and measures.",
                        ),
                        (
                            "Risk score uses diagnosis category, allowed amount band, and denial history.",
                            "python/score_claim_risk.py#L70-L132",
                            "Medium",
                            "Externalise config-driven mappings before target design.",
                        ),
                        (
                            "Sensitive member and diagnosis fields flow to the mart.",
                            "mart.claims_adjudication schema",
                            "High",
                            "Classify sensitive fields and enforce masking/access controls.",
                        ),
                    ],
                    start=1,
                )
            ]
        }
    if function_name == "summarise_dq_risks":
        return {
            "risks": [
                "Eligibility rejects must be reconcilable.",
                "Risk scoring loop can cause runtime and cost risk.",
            ],
            "narrative": "The most material risks are eligibility reject transparency and scalable risk scoring.",
        }
    if function_name == "infer_pipeline_ownership":
        return {
            "domain": "claims adjudication",
            "consumers": [],
            "compliance_context": ["PII present; specific regulations not supplied"],
            "inferred_owner": None,
        }
    return {}


@pytest.mark.usefixtures("_reset_tracer_between_tests")
def test_real_world_agent1_claims_fixture_generates_agent3_ready_outputs(
    tmp_path,
    monkeypatch,
):
    """Feed a production-like Agent 1 report through Agent 2 and verify handoff."""
    monkeypatch.setenv("DOC_AGENT_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("DOC_AGENT_CHECKPOINT_DIR", str(tmp_path / "ck"))
    monkeypatch.setenv("DOC_AGENT_TRACE_DIR", str(tmp_path / "tr"))

    from document_code_agent import config as _config

    _config.settings = _config.Settings()
    _config.settings.ensure_dirs()
    reset_openai_client()

    with patch(
        "document_code_agent.llm.openai_client.OpenAIClient.call_json",
        new=_fake_claims_call_json,
    ), patch(
        "document_code_agent.llm.openai_client.OpenAIClient.__init__",
        lambda self, api_key=None, token_meter=None: setattr(
            self,
            "token_meter",
            TokenMeter(),
        ) or None,
    ):
        final = run_document_code_agent(FIXTURE)

    assert final.agent_phase_status == AgentPhaseStatus.AWAITING_APPROVAL

    tech_path = Path(final.documentation.technical_specification)
    func_path = Path(final.documentation.functional_specification)
    meta_path = Path(final.documentation.metadata_sidecar)

    assert tech_path.exists()
    assert func_path.exists()
    assert meta_path.exists()

    tech_md = tech_path.read_text(encoding="utf-8")
    func_md = func_path.read_text(encoding="utf-8")
    sidecar = json.loads(meta_path.read_text(encoding="utf-8"))
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))

    assert "## 4. Column-Level Lineage" in tech_md
    assert "Table-Level Lineage Fallback" not in tech_md
    assert "Column-level lineage is available from Agent 1" in tech_md
    assert "Wildcard lineage rows are suitable" not in tech_md
    assert "Claims Eligibility and Adjudication Pipeline" in func_md
    assert "## 9. Migration Success Criteria" in func_md
    assert "## 10. Agent 3 Consumption Guidance" in func_md
    assert "Claims Operations Lead" in func_md
    assert "Eligible Claim Count" in func_md
    assert "Pipeline completion time" in func_md
    assert "HIPAA" in func_md

    assert sidecar["pipeline_id"] == "legacy_claims_eligibility"
    assert sidecar["report_id"] == fixture["report_id"]
    assert sidecar["artifacts"]["technical_spec"]["sha256"] == hashlib.sha256(
        tech_path.read_bytes()
    ).hexdigest()
    assert sidecar["artifacts"]["functional_spec"]["sha256"] == hashlib.sha256(
        func_path.read_bytes()
    ).hexdigest()
    assert sidecar["source_analysis"]["source_ingestion"] == fixture["source_ingestion"]
    assert sidecar["input_artifact_versions"]["column_lineage_entries"] == len(
        fixture["column_lineage"]
    )
    assert sidecar["input_artifact_versions"]["transformation_steps"] == len(
        fixture["transformation_steps"]
    )
    assert sidecar["input_artifact_versions"]["business_rules"] == len(
        fixture["business_rules"]
    )
    assert sidecar["lineage_quality"]["is_column_level"] is True
    assert sidecar["lineage_quality"]["wildcard_lineage_rows"] == 0
    assert sidecar["lineage_quality"]["input_column_lineage_entries"] == len(
        fixture["column_lineage"]
    )
    assert sidecar["lineage_quality"]["rendered_lineage_rows"] == len(
        fixture["column_lineage"]
    )
    assert sidecar["agent3_readiness"]["ready_for_business_analysis"] is True
    assert sidecar["agent3_readiness"]["ready_for_code_generation"] is False
    assert (
        "Open questions or low-confidence items require orchestrator HITL resolution before code generation."
        in sidecar["agent3_readiness"]["code_generation_blockers"]
    )
    assert sidecar["transformation_steps"][0]["source_file_path"] == "sql/extract_claims.sql"
    assert sidecar["business_constraints"][0]["business_rule_id"] == "br_001"
    assert sidecar["stakeholders"] == fixture["stakeholders"]
    assert sidecar["kpis"] == fixture["kpis"]
    assert sidecar["operational_requirements"] == fixture["operational_requirements"]
    assert sidecar["compliance_context"] == fixture["compliance_context"]
    assert sidecar["migration_success_criteria"] == fixture["migration_success_criteria"]
    assert [step["step_id"] for step in sidecar["transformation_steps"]] == [
        step["step_id"] for step in fixture["transformation_steps"]
    ]
    for actual, expected in zip(
        sidecar["schema_inventory"],
        fixture["schema_inventory"],
        strict=True,
    ):
        assert {key: actual[key] for key in expected} == expected
    assert sidecar["anti_patterns_summary"] == fixture["anti_patterns_summary"]
    assert sidecar["coverage_metrics"] == fixture["coverage_metrics"]
    assert not any(
        warning["check_id"] == "WARN_LINEAGE_FALLBACK"
        for warning in sidecar["cross_validation_warnings"]
    )
    assert any(
        check["check_id"] == "CHECK_6"
        and check["name"] == "lineage_presence_coverage"
        and check["passed"]
        for check in sidecar["cross_validation"]
    )
