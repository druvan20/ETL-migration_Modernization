from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.Agents.architecture_agent.nodes.generate_blueprint import PHASES
from tests.fixtures.global_state_factory import build_global_state


@pytest.fixture
def agent4_artifact_dir(tmp_path) -> Path:
    path = tmp_path / "agent4" / "artifacts"
    path.mkdir(parents=True)
    return path


@pytest.fixture
def sample_manifest() -> dict:
    return {
        "pipelines": [
            {
                "pipeline_id": "pipe_1",
                "name": "Daily Customer Load",
                "dependencies": [],
                "jobs": [
                    {
                        "job_id": "job_extract",
                        "name": "extract_customers",
                        "type": "ingest",
                    },
                    {
                        "job_id": "job_transform",
                        "name": "transform_customers",
                        "type": "transform",
                    },
                ],
            },
        ],
    }


@pytest.fixture
def sample_blueprint(sample_manifest: dict) -> dict:
    return {
        "blueprint_version": "1.0",
        "phases": PHASES,
        "job_phase_assignments": [
            {
                "pipeline_id": "pipe_1",
                "job_id": "job_extract",
                "job_name": "extract_customers",
                "job_type": "ingest",
                "phase": "P1",
                "rationale": "Landing and extract jobs prepare target foundations.",
            },
            {
                "pipeline_id": "pipe_1",
                "job_id": "job_transform",
                "job_name": "transform_customers",
                "job_type": "transform",
                "phase": "P2",
                "rationale": "Transformation jobs are migrated in the core phase.",
            },
        ],
        "future_state_constraints": {"summary": "Use Agent 3 guidance."},
    }


@pytest.fixture
def sample_future_state_brief() -> dict:
    return {
        "target_services": ["Cloud Storage", "Dataproc Serverless", "BigQuery"],
        "target_options_ranked": {
            "options": [
                {
                    "rank": 1,
                    "option_name": "GCP Data Lakehouse",
                    "platform_family": "gcp",
                    "services": ["Cloud Storage", "Dataproc Serverless", "BigQuery"],
                    "constraints": ["Batch SLA under 60 minutes"],
                }
            ],
        },
        "recommended_architecture_inputs": {
            "ranked_target_option_names": ["GCP Data Lakehouse"],
            "non_functional_constraints": ["Batch SLA under 60 minutes"],
            "architecture_decisions_needed": ["Confirm target region"],
            "data_governance_requirements": ["Mask PII"],
            "sizing_assumptions_to_validate": ["Peak rows"],
        },
        "migration_risks": [
            {
                "risk_id": "risk_1",
                "description": "Legacy reconciliation gaps",
                "severity": "high",
                "mitigation": "Parallel run validation",
            }
        ],
        "non_functional_targets": {"sla_minutes": 60},
    }


@pytest.fixture
def sample_analysis_report() -> dict:
    return {
        "pipeline_id": "pipe_1",
        "repository_metadata": {
            "file_inventory": [
                {"file_id": "file_1", "file_path": "jobs/load.sql", "language": "SQL"}
            ]
        },
        "transformation_steps": [
            {
                "step_id": "step_1",
                "source_file_id": "file_1",
                "description": "Load customers",
                "source_tables": ["raw.customers"],
                "target_tables": ["curated.customers"],
            }
        ],
        "business_rules": [
            {
                "rule_id": "BR-001",
                "description": "Only active customers are published.",
            }
        ],
    }


@pytest.fixture
def sample_technical_spec() -> dict:
    return {
        "schema_definitions": [
            {"table": "curated.customers", "columns": [{"name": "customer_id", "type": "string"}]}
        ],
        "lineage": [
            {
                "target_table": "curated.customers",
                "target_column": "customer_id",
                "source_tables": ["raw.customers"],
                "source_columns": ["customer_id"],
                "via_step": "step_1",
            }
        ],
        "dq_issues": [
            {"issue_id": "DQ-001", "location": "step_1", "description": "Reject null ids"}
        ],
    }


@pytest.fixture
def sample_functional_spec() -> dict:
    return {
        "constraints": [
            {
                "constraint_id": "BC-001",
                "business_rule_id": "BR-001",
                "description": "Publish active customers only.",
            }
        ],
        "acceptance_criteria": ["Row counts reconcile"],
    }


@pytest.fixture
def agent4_state(
    agent4_artifact_dir: Path,
    sample_manifest: dict,
    sample_blueprint: dict,
    sample_future_state_brief: dict,
    sample_analysis_report: dict,
    sample_technical_spec: dict,
    sample_functional_spec: dict,
) -> dict:
    return {
        "run_id": "agent4-unit",
        "workspace_path": str(agent4_artifact_dir.parent),
        "artifact_dir": str(agent4_artifact_dir),
        "target_config": {"target_platform": "gcp"},
        "trace_context": {},
        "manifest": sample_manifest,
        "analysis_report": sample_analysis_report,
        "technical_spec": sample_technical_spec,
        "functional_spec": sample_functional_spec,
        "future_state_brief": sample_future_state_brief,
        "canonical_inputs": {
            "source_inventory": [{"file_id": "file_1", "file_path": "jobs/load.sql"}],
            "transformation_steps": sample_analysis_report["transformation_steps"],
            "business_rules": sample_analysis_report["business_rules"],
            "schema_inventory": sample_technical_spec["schema_definitions"],
            "lineage": sample_technical_spec["lineage"],
            "dq_issues": sample_technical_spec["dq_issues"],
            "business_constraints": sample_functional_spec["constraints"],
        },
        "blueprint": sample_blueprint,
        "blueprint_path": str(agent4_artifact_dir / "migration_blueprint.json"),
        "phased_plan_body_md": "### P1: Foundation\n\nPrepare landing zone.\n",
        "env_topology_md": "### Target Platform: GCP\n\nUse governed zones.\n",
        "implementation_readiness_md": "### Implementation Readiness Controls\n\n- Validate rows.\n",
        "diagrams_mermaid": {
            "architecture_overview": "flowchart LR\nLegacy --> Target",
            "phase_P1": "flowchart LR\nStart --> Extract",
            "phase_P2": "flowchart LR\nStart --> Transform",
            "phase_P3": "flowchart LR\nStart --> Validate",
            "phase_P4": "flowchart LR\nStart --> Cutover",
        },
        "safety_md": "### Safety\n\nRollback if validation fails.\n",
        "architecture_reasoning_md": "Architecture reasoning.",
        "migration_plan_md": "# Agent 4 Migration Plan Draft\n",
        "build_spec": {
            "build_spec_version": "1.0",
            "target_platform": "gcp",
            "implementation_units": [
                {
                    "unit_id": "unit_pipe_1_job_transform",
                    "pipeline_id": "pipe_1",
                    "phase": "P2",
                    "source_jobs": ["job_transform"],
                    "source_files": ["jobs/load.sql"],
                    "transformation_step_ids": ["step_1"],
                    "business_rule_ids": ["BR-001"],
                    "schema_refs": ["curated.customers"],
                    "target_components": ["Dataproc job"],
                    "target_services": ["Dataproc Serverless"],
                    "expected_artifact_types": ["pyspark"],
                    "implementation_prerequisites": ["Landing zone ready"],
                    "hitl_prerequisites": ["Approve active customer rule"],
                    "acceptance_criteria": ["Row counts reconcile"],
                    "validation_checks": ["Compare source and target row counts"],
                }
            ],
            "dependencies": [],
            "validation_plan": {"reconciliation_checks": ["row_count"]},
            "source_refs": {
                "migration_plan_ref": str(agent4_artifact_dir / "migration_plan_draft.md"),
                "technical_spec_ref": str(agent4_artifact_dir / "technical.json"),
                "functional_spec_ref": str(agent4_artifact_dir / "functional.json"),
                "future_state_brief_ref": str(agent4_artifact_dir / "brief.json"),
                "blueprint_ref": str(agent4_artifact_dir / "migration_blueprint.json"),
            },
        },
        "hitl_decision": "approved",
        "hitl_reviewer": "architect@example.com",
        "hitl_comments": "Approved",
        "gate_id": "agent_4_review::agent4-unit",
        "review_iteration": 0,
        "review_history": [{"iteration": 0, "decision": "draft"}],
        "section_feedback": {},
        "sections_to_regenerate": [],
        "enable_llm_generation": False,
        "manifest_ref": str(agent4_artifact_dir / "manifest.json"),
        "analysis_report_ref": str(agent4_artifact_dir / "analysis.json"),
        "technical_spec_ref": str(agent4_artifact_dir / "technical.json"),
        "functional_spec_ref": str(agent4_artifact_dir / "functional.json"),
        "future_state_brief_ref": str(agent4_artifact_dir / "brief.json"),
        "global_state": build_global_state(
            run_id="agent4-unit",
            workspace_path=agent4_artifact_dir.parent,
        ),
    }


@pytest.fixture
def input_ref_files(agent4_artifact_dir: Path, sample_manifest, sample_analysis_report, sample_technical_spec, sample_functional_spec, sample_future_state_brief) -> dict[str, Path]:
    paths = {
        "manifest": agent4_artifact_dir / "manifest.json",
        "analysis": agent4_artifact_dir / "analysis.json",
        "technical": agent4_artifact_dir / "technical.json",
        "functional": agent4_artifact_dir / "functional.json",
        "combined": agent4_artifact_dir / "combined.json",
        "brief": agent4_artifact_dir / "brief.json",
    }
    payloads = {
        "manifest": sample_manifest,
        "analysis": sample_analysis_report,
        "technical": sample_technical_spec,
        "functional": sample_functional_spec,
        "combined": {"technical": sample_technical_spec, "functional": sample_functional_spec},
        "brief": sample_future_state_brief,
    }
    for key, path in paths.items():
        path.write_text(json.dumps(payloads[key]), encoding="utf-8")
    return paths
