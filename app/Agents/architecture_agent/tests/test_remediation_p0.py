"""Regression tests for Agent 4 remediation evidence handling."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.Agents.architecture_agent.nodes.critique_review import _deterministic_findings
from app.Agents.architecture_agent.nodes.generate_blueprint import _deterministic_blueprint
from app.Agents.architecture_agent.nodes.generate_build_spec import (
    _merge_llm_build_spec,
)
from app.Agents.architecture_agent.nodes.generate_implementation_readiness import (
    _deterministic_implementation_readiness,
)
from app.Agents.architecture_agent.nodes.load_inputs import _load_or_create_manifest
from app.Agents.architecture_agent.tools.json_validator import (
    validate_blueprint_against_manifest,
)
from app.Agents.architecture_agent.tools.manifest_derivation import (
    derive_manifest_from_analysis,
)
from app.Agents.architecture_agent.tools.upstream_normalizer import (
    normalize_upstream_artifacts,
)


INPUT3 = Path("workspace/input3")
REQUIRED_INPUT3_FILES = (
    "legacy_analysis_report.json",
    "technical_spec_v1.json",
    "functional_spec_v1.json",
    "COBOL-repo-005-agent3-manual-test_future_state_brief.json",
)


def _read_json(name: str) -> dict:
    return json.loads((INPUT3 / name).read_text(encoding="utf-8"))


class Agent4RemediationP0Tests(unittest.TestCase):
    def setUp(self) -> None:
        missing = [name for name in REQUIRED_INPUT3_FILES if not (INPUT3 / name).is_file()]
        if missing:
            raise unittest.SkipTest(
                "Agent 4 sample workspace/input3 files are not present: "
                + ", ".join(missing)
            )

        self.analysis_report = _read_json("legacy_analysis_report.json")
        self.technical_spec = _read_json("technical_spec_v1.json")
        self.functional_spec = _read_json("functional_spec_v1.json")
        self.future_state_brief = _read_json(
            "COBOL-repo-005-agent3-manual-test_future_state_brief.json"
        )
        self.canonical_inputs = normalize_upstream_artifacts(
            self.analysis_report,
            self.technical_spec,
            self.functional_spec,
            self.future_state_brief,
        )
        self.manifest = derive_manifest_from_analysis(
            self.analysis_report,
            "workspace/input3/legacy_analysis_report.json",
        )
        self.state = {
            "run_id": "test",
            "manifest": self.manifest,
            "analysis_report": self.analysis_report,
            "technical_spec": self.technical_spec,
            "functional_spec": self.functional_spec,
            "future_state_brief": self.future_state_brief,
            "canonical_inputs": self.canonical_inputs,
        }

    def test_normalizer_extracts_input3_nested_specs(self) -> None:
        self.assertEqual(len(self.canonical_inputs["traceability_matrix"]), 1754)
        self.assertEqual(len(self.canonical_inputs["transformation_step_catalog"]), 116)
        self.assertEqual(len(self.canonical_inputs["business_constraints"]), 11)
        self.assertEqual(len(self.canonical_inputs["schema_definitions"]), 4)

    def test_blueprint_preserves_manifest_job_ids(self) -> None:
        blueprint = _deterministic_blueprint(self.state)
        validate_blueprint_against_manifest(blueprint, self.manifest)
        job_ids = {assignment["job_id"] for assignment in blueprint["job_phase_assignments"]}
        self.assertIn("DRIVER2", job_ids)
        self.assertNotIn("manifest_job_ordinal_001", job_ids)

    def test_readiness_does_not_false_claim_missing_traceability(self) -> None:
        readiness = _deterministic_implementation_readiness(self.state)
        self.assertNotIn("No structured traceability records were available", readiness)
        self.assertNotIn("No transformation step catalog was available", readiness)
        self.assertNotIn("No structured business-rule decisions were available", readiness)
        self.assertIn("Traceability coverage includes 1754 canonical upstream rows", readiness)

    def test_critique_rejects_evidence_loss(self) -> None:
        broken_state = dict(self.state)
        broken_state.update(
            {
                "implementation_readiness_md": (
                    "No structured traceability records were available.\n"
                    "No transformation step catalog was available.\n"
                    "No structured business-rule decisions were available.\n"
                ),
                "migration_plan_md": "draft",
                "blueprint": {
                    "job_phase_assignments": [
                        {
                            "pipeline_id": self.manifest["pipelines"][0]["pipeline_id"],
                            "job_id": "manifest_job_ordinal_001",
                        }
                    ]
                },
            }
        )
        findings = _deterministic_findings(broken_state)
        self.assertTrue(any("Canonical traceability has 1754 rows" in item for item in findings))
        self.assertTrue(any("manifest_job_ordinal placeholders" in item for item in findings))

    def test_build_spec_merge_preserves_source_job_ids(self) -> None:
        seed = {
            "build_spec_version": "1.0",
            "target_platform": "target platform",
            "implementation_units": [
                {
                    "unit_id": "etl-repo-005__wf_m_q1",
                    "pipeline_id": "etl-repo-005",
                    "phase": "P2",
                    "description": "seed",
                    "source_jobs": ["wf_m_q1"],
                    "source_files": ["Q1/wf_m_q1.XML"],
                    "transformation_step_ids": ["infa_001"],
                    "business_rule_ids": ["BR-001"],
                    "schema_refs": ["Q1"],
                    "target_components": ["q1"],
                    "target_services": [],
                    "expected_artifact_types": ["target_pipeline_code"],
                    "implementation_prerequisites": ["Approved migration plan"],
                    "hitl_prerequisites": [],
                    "acceptance_criteria": ["pass"],
                    "validation_checks": ["reconcile"],
                }
            ],
            "dependencies": [],
            "validation_plan": {"reconciliation_checks": ["seed check"]},
            "source_refs": {"blueprint_ref": "blueprint.json"},
        }
        llm = {
            "implementation_units": [
                {
                    "unit_id": "etl-repo-005__wf_m_q1",
                    "pipeline_id": "etl-repo-005",
                    "source_jobs": [
                        {"pipeline_id": "etl-repo-005", "job_id": "wf_m_q1"}
                    ],
                    "description": "enriched",
                    "validation_checks": ["llm check"],
                }
            ]
        }
        merged = _merge_llm_build_spec(seed, llm)
        unit = merged["implementation_units"][0]
        self.assertEqual(unit["description"], "enriched")
        self.assertEqual(unit["source_jobs"], ["wf_m_q1"])
        self.assertEqual(unit["pipeline_id"], "etl-repo-005")


class ManifestDerivationPipelineYamlTests(unittest.TestCase):
    def _write_demo_sources(self, root: Path) -> tuple[Path, dict]:
        run_root = root / "workspace" / "pipelines_demo"
        source_root = run_root / "input" / "agent_1_source"
        output_context = run_root / "output" / "context"
        output_context.mkdir(parents=True)

        retail_root = source_root / "retail_orders"
        support_root = source_root / "support_tickets"
        (retail_root / "jobs").mkdir(parents=True)
        (support_root / "jobs").mkdir(parents=True)
        (retail_root / "pipeline.yaml").write_text(
            """
pipeline_id: retail_orders
description: Legacy daily customer order mart pipeline.
schedule: "0 2 * * *"
jobs:
  - job_id: clean_orders
    type: sql
    path: jobs/01_load_clean_orders.sql
    inputs: [raw_orders, raw_customers, raw_payments]
    outputs: [stg_clean_orders]
  - job_id: customer_order_summary
    type: python
    path: jobs/02_customer_order_summary.py
    inputs: [stg_clean_orders]
    outputs: [mart_customer_order_summary.csv]
""".strip(),
            encoding="utf-8",
        )
        (support_root / "pipeline.yaml").write_text(
            """
pipeline_id: support_tickets
description: Legacy daily support ticket SLA mart pipeline.
schedule: "30 3 * * *"
jobs:
  - job_id: enrich_tickets
    type: sql
    path: jobs/01_load_enrich_tickets.sql
    inputs: [raw_tickets, raw_customers, raw_agents]
    outputs: [stg_enriched_tickets]
  - job_id: agent_sla_summary
    type: python
    path: jobs/02_agent_sla_summary.py
    inputs: [stg_enriched_tickets]
    outputs: [mart_agent_sla_summary.csv]
""".strip(),
            encoding="utf-8",
        )
        for path in (
            retail_root / "jobs" / "01_load_clean_orders.sql",
            retail_root / "jobs" / "02_customer_order_summary.py",
            support_root / "jobs" / "01_load_enrich_tickets.sql",
            support_root / "jobs" / "02_agent_sla_summary.py",
        ):
            path.write_text("-- placeholder\n", encoding="utf-8")

        analysis_report = {
            "pipeline_id": "pipelines_demo",
            "pipeline_name": "pipelines_demo",
            "source_ingestion": {"source_root": str(source_root)},
            "legacy_sources": [
                {"file_path": "retail_orders/pipeline.yaml", "language": "YAML", "parser_used": "llm_only"},
                {"file_path": "retail_orders/jobs/01_load_clean_orders.sql", "language": "SQL", "parser_used": "sql"},
                {"file_path": "retail_orders/jobs/02_customer_order_summary.py", "language": "Python", "parser_used": "python"},
                {"file_path": "support_tickets/pipeline.yaml", "language": "YAML", "parser_used": "llm_only"},
                {"file_path": "support_tickets/jobs/01_load_enrich_tickets.sql", "language": "SQL", "parser_used": "sql"},
                {"file_path": "support_tickets/jobs/02_agent_sla_summary.py", "language": "Python", "parser_used": "python"},
            ],
        }
        analysis_report_ref = output_context / "legacy_analysis_report.json"
        analysis_report_ref.write_text(json.dumps(analysis_report), encoding="utf-8")
        return analysis_report_ref, analysis_report

    def test_derives_manifest_jobs_from_pipeline_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            analysis_report_ref, analysis_report = self._write_demo_sources(Path(tmp))

            manifest = derive_manifest_from_analysis(
                analysis_report,
                str(analysis_report_ref),
            )

        pipelines = {pipeline["pipeline_id"]: pipeline for pipeline in manifest["pipelines"]}
        self.assertEqual(set(pipelines), {"retail_orders", "support_tickets"})
        self.assertEqual(
            [job["job_id"] for job in pipelines["retail_orders"]["jobs"]],
            ["clean_orders", "customer_order_summary"],
        )
        self.assertEqual(
            [job["job_id"] for job in pipelines["support_tickets"]["jobs"]],
            ["enrich_tickets", "agent_sla_summary"],
        )
        self.assertIn(
            "retail_orders/jobs/01_load_clean_orders.sql",
            pipelines["retail_orders"]["jobs"][0]["source_refs"],
        )

        blueprint = _deterministic_blueprint({"manifest": manifest})
        validate_blueprint_against_manifest(blueprint, manifest)

    def test_does_not_promote_unreferenced_support_files_as_jobs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_root = Path(tmp) / "workspace" / "run"
            source_root = run_root / "input" / "agent_1_source"
            output_context = run_root / "output" / "context"
            source_root.mkdir(parents=True)
            output_context.mkdir(parents=True)
            ci_root = source_root / ".github" / "workflows"
            ci_root.mkdir(parents=True)
            (source_root / "pipeline.yaml").write_text("pipeline_id: empty\n", encoding="utf-8")
            (source_root / "scratch.sql").write_text("select 1;\n", encoding="utf-8")
            (ci_root / "build.yml").write_text(
                """
name: CI
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - run: pytest
""".strip(),
                encoding="utf-8",
            )
            analysis_report = {
                "pipeline_id": "empty",
                "pipeline_name": "empty",
                "source_ingestion": {"source_root": str(source_root)},
                "legacy_sources": [
                    {"file_path": "pipeline.yaml", "language": "YAML", "parser_used": "llm_only"},
                    {"file_path": "scratch.sql", "language": "SQL", "parser_used": "sql"},
                    {"file_path": ".github/workflows/build.yml", "language": "YAML", "parser_used": "llm_only"},
                ],
            }
            analysis_report_ref = output_context / "legacy_analysis_report.json"

            manifest = derive_manifest_from_analysis(
                analysis_report,
                str(analysis_report_ref),
            )

        self.assertEqual(
            sum(len(pipeline["jobs"]) for pipeline in manifest["pipelines"]),
            0,
        )
        self.assertEqual(
            manifest["manifest_quality_warnings"],
            ["No reliable migration units were found in workflow metadata or approved source classes."],
        )
        self.assertIn(
            "scratch.sql",
            {
                artifact["source_ref"]
                for artifact in manifest["pipelines"][0]["supporting_artifacts"]
            },
        )

    def test_empty_provided_manifest_is_rederived_before_blueprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            analysis_report_ref, analysis_report = self._write_demo_sources(root)
            empty_manifest_ref = root / "empty_manifest.json"
            empty_manifest_ref.write_text(
                json.dumps({"pipelines": [{"pipeline_id": "empty", "jobs": []}]}),
                encoding="utf-8",
            )
            artifact_dir = root / "agent4_artifacts"

            manifest, manifest_ref, _ = _load_or_create_manifest(
                {
                    "run_id": "pipelines_demo",
                    "manifest_ref": str(empty_manifest_ref),
                    "analysis_report_ref": str(analysis_report_ref),
                },
                analysis_report,
                str(artifact_dir),
            )

        self.assertNotEqual(manifest_ref, str(empty_manifest_ref))
        self.assertEqual(
            sum(len(pipeline["jobs"]) for pipeline in manifest["pipelines"]),
            4,
        )
        blueprint = _deterministic_blueprint({"manifest": manifest})
        validate_blueprint_against_manifest(blueprint, manifest)


if __name__ == "__main__":
    unittest.main()
