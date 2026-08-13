# filename: tests/test_end_to_end.py

"""End-to-end smoke test of the full Agent 2 graph against the sample fixture.

LLM calls are stubbed so the test does not require an OpenAI key and runs
deterministically in CI. The deterministic nodes (1, 2a, 4, 5) and graph
wiring are exercised for real.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from document_code_agent.agent import run_document_code_agent
from document_code_agent.nodes.node2b_tech_llm import (
    _normalise_dq_issue,
    _normalise_error_pattern,
)
from document_code_agent.schemas.migration_context import AgentPhaseStatus

FIXTURE = Path(__file__).parent / "fixtures" / "legacy_analysis_report.json"


def _fake_call_json(self, function_name: str, system_prompt: str, user_prompt: str,
                    model=None, temperature=None):
    """Deterministic, schema-compliant stub for every LLM call in Agent 2."""
    if function_name == "generate_transformation_pseudocode":
        return {
            "pseudocode": [
                {
                    "step_id": f"step_00{i}",
                    "language": "pseudocode",
                    "code": f"-- pseudocode for step_00{i}",
                    "notes": None,
                    "confidence": "High",
                }
                for i in range(1, 6)
            ]
        }
    if function_name == "identify_dq_issues":
        return {
            "dq_issues": [
                {
                    "issue_id": "DQ-001",
                    "severity": "High",
                    "location": "step_004",
                    "description": "Silent null drop on loyalty_tier",
                    "recommendation": "Preserve null rows; flag in target",
                }
            ]
        }
    if function_name == "extract_error_handling_patterns":
        return {
            "error_patterns": [
                {
                    "pattern_id": "EH-001",
                    "location": "enrich_customer_segments.py",
                    "behaviour": "Broad except logs and continues",
                    "risk": "Errors hidden from monitoring",
                }
            ]
        }
    if function_name == "generate_executive_summary":
        return {
            "pipeline_name": "Retail Transaction Aggregation",
            "summary": "Nightly consolidation of POS transactions into a monthly mart.",
            "business_purpose": "Single source of truth for retail transaction analytics.",
            "primary_consumers": ["Finance", "Marketing", "Regional Ops"],
        }
    if function_name == "generate_data_flow_narrative":
        return {
            "narrative": "Each night the pipeline ingests, cleans, enriches and publishes data.",
            "steps": [
                "Ingest from 14 POS systems",
                "Clean and currency-normalise",
                "Apply region adjustments",
                "Enrich with loyalty tier",
                "Merge into monthly mart",
            ],
        }
    if function_name == "generate_mermaid_diagrams":
        return {
            "diagrams": [
                {
                    "diagram_type": "flowchart",
                    "mermaid_source": (
                        "flowchart LR\n"
                        "  A[POS] --> B[Raw]\n  B --> C[Clean]\n"
                        "  C --> D[Enriched]\n  D --> E[Mart]"
                    ),
                },
                {
                    "diagram_type": "sequence",
                    "mermaid_source": "sequenceDiagram\n  POS->>Raw: extract",
                },
            ]
        }
    if function_name == "build_business_glossary":
        return {
            "glossary": [
                {"term": "Transaction", "definition": "A single completed sale.",
                 "related_columns": ["txn_id"]},
                {"term": "Loyalty Tier",
                 "definition": "Customer status: Bronze, Silver, Gold, Platinum.",
                 "related_columns": ["loyalty_tier"]},
            ]
        }
    if function_name == "extract_business_constraints":
        return {
            "constraints": [
                {
                    "constraint_id": f"BC-00{i}",
                    "description": f"Constraint derived from br_00{i}",
                    "origin": f"br_00{i}",
                    "migration_note": "Preserve in target platform",
                    "priority": "Medium",
                }
                for i in range(1, 6)
            ]
        }
    if function_name == "summarise_dq_risks":
        return {
            "risks": ["Silent null drop risks under-reporting"],
            "narrative": "Key risks centre on undocumented null handling in enrichment.",
        }
    if function_name == "infer_pipeline_ownership":
        return {
            "domain": "Retail Finance",
            "consumers": ["Finance", "Marketing"],
            "compliance_context": ["GDPR", "CCPA"],
            "inferred_owner": "Pipeline Engineering",
        }
    return {}


@pytest.mark.usefixtures("_reset_tracer_between_tests")
def test_end_to_end_with_stubbed_llm(tmp_path, monkeypatch):
    """Run the full graph with all LLM calls stubbed."""
    # Redirect outputs into the pytest tmp dir
    monkeypatch.setenv("DOC_AGENT_OUTPUT_DIR", str(tmp_path / "out"))
    monkeypatch.setenv("DOC_AGENT_CHECKPOINT_DIR", str(tmp_path / "ck"))
    monkeypatch.setenv("DOC_AGENT_TRACE_DIR", str(tmp_path / "tr"))
    # Reload settings to pick up env overrides
    from document_code_agent import config as _config
    _config.settings = _config.Settings()
    _config.settings.ensure_dirs()

    # Patch the LLM client so no network call is made
    with patch(
        "document_code_agent.llm.openai_client.OpenAIClient.call_json",
        new=_fake_call_json,
    ), patch(
        "document_code_agent.llm.openai_client.OpenAIClient.__init__",
        lambda self, api_key=None, token_meter=None: setattr(
            self, "token_meter", __import__(
                "document_code_agent.observability.token_meter",
                fromlist=["TokenMeter"],
            ).TokenMeter()
        ) or None,
    ):
        final = run_document_code_agent(FIXTURE)

    assert final.agent_phase_status == AgentPhaseStatus.AWAITING_APPROVAL
    assert final.documentation.technical_specification is not None
    assert final.documentation.functional_specification is not None
    assert final.documentation.metadata_sidecar is not None
    assert Path(final.documentation.technical_specification).exists()
    assert Path(final.documentation.functional_specification).exists()
    assert Path(final.documentation.metadata_sidecar).exists()


def test_node2b_error_pattern_normalisation_handles_null_behaviour():
    pattern = _normalise_error_pattern(
        {"pattern_id": "EH-001", "location": "legacy.xml", "behaviour": None},
        1,
    )

    assert pattern.pattern_id == "EH-001"
    assert pattern.location == "legacy.xml"
    assert "Behaviour not specified" in pattern.behaviour


def test_node2b_dq_normalisation_builds_fallback_issue():
    issue = _normalise_dq_issue(
        {"pattern": "null_marker", "location": "Q1", "severity": "Low"},
        1,
    )

    assert issue.issue_id == "DQ-AUTO-001"
    assert issue.location == "Q1"
    assert issue.description == "null_marker"
    assert issue.recommendation
