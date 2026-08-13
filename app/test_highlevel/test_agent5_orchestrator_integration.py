from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.Agents.etl_developer_agent import orchestrator_adapter
from app.Agents.orchestrator.open_questions import refresh_open_questions_for_node
from app.Agents.orchestrator.persistence import load_state
from app.mmis_global_state import (
    MacroReviewPhase,
    MMISGlobalState,
)


def test_agent5_adapter_runs_with_orchestrator_refs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "workspace" / "run-001"
    build_spec_ref = workspace / "output" / "docs" / "architecture_agent" / "build_spec.json"
    migration_plan_ref = workspace / "output" / "docs" / "architecture_agent" / "migration_plan.md"
    build_spec_ref.parent.mkdir(parents=True)
    build_spec_ref.write_text(
        json.dumps(
            {
                "pipeline_id": "claims_pipeline",
                "implementation_units": [
                    {
                        "unit_id": "claim_fact",
                        "source_job_name": "legacy_claim_job",
                        "outputs": ["curated.claim_fact"],
                        "description": "Build claim fact pipeline.",
                        "acceptance_criteria": ["Claim fact output is reconciled."],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    migration_plan_ref.write_text("# Migration Plan\n", encoding="utf-8")

    calls: dict[str, object] = {}

    class FakeRunner:
        def __init__(self, output_root: Path, status_callback=None) -> None:
            calls["output_root"] = output_root
            calls["status_callback"] = status_callback

        def run(self, files, run_id=None, repo_path=None):
            calls["files"] = files
            calls["run_id"] = run_id
            calls["repo_path"] = repo_path
            source_output = Path(calls["output_root"]) / "run-001" / "output"
            generated_files = {
                "dags/claim_dag.py": "# dag\n",
                "pyspark/claim_job.py": "# pyspark\n",
                "terraform/main.tf": "# terraform\n",
                "tests/test_claim_job.py": "# tests\n",
                "agent5_context/source_inventory.json": "{}\n",
            }
            for relative_path, content in generated_files.items():
                destination = source_output / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(content, encoding="utf-8")
            manifest_ref = source_output / "manifest" / "agent5_manifest.json"
            manifest_ref.parent.mkdir(parents=True, exist_ok=True)
            manifest_ref.write_text(
                json.dumps(
                    {
                        "status": "PUBLISHED",
                        "quality_gate": "PASS",
                        "artifacts": [
                            {
                                "artifact_type": "pyspark_job",
                                "path": (source_output / "pyspark" / "claim_job.py").as_posix(),
                                "status": "generated",
                            }
                        ],
                        "validation_results": [
                            {
                                "check_name": "python_syntax",
                                "status": "PASS",
                                "message": "Python syntax valid",
                                "path": (source_output / "pyspark" / "claim_job.py").as_posix(),
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            return SimpleNamespace(
                status="PUBLISHED",
                quality_gate="PASS",
                output_root=source_output.as_posix(),
                manifest_ref=manifest_ref.as_posix(),
                recommended_action="ACCEPTABLE_FOR_REVIEW",
            )

    monkeypatch.setattr(orchestrator_adapter, "Agent5Runner", FakeRunner)

    state = MMISGlobalState(
        run_id="run-001",
        workspace_path=workspace.as_posix(),
        target_config={"pipeline_name": "claims_pipeline"},
        build_spec_ref=build_spec_ref.as_posix(),
        migration_plan_ref=migration_plan_ref.as_posix(),
    )

    updated = orchestrator_adapter.run(state)

    assert updated.final_artifacts_ref == (workspace / "output" / "manifest" / "agent5_manifest.json").as_posix()
    assert state.final_artifacts_ref is None
    assert (workspace / "output" / "dags" / "claim_dag.py").is_file()
    assert (workspace / "output" / "pyspark" / "claim_job.py").is_file()
    assert (workspace / "output" / "terraform" / "main.tf").is_file()
    assert (workspace / "output" / "tests" / "test_claim_job.py").is_file()
    assert (workspace / "output" / "context" / "agent5_context" / "source_inventory.json").is_file()
    published_manifest = json.loads((workspace / "output" / "manifest" / "agent5_manifest.json").read_text(encoding="utf-8"))
    assert published_manifest["artifacts"][0]["path"] == (workspace / "output" / "pyspark" / "claim_job.py").as_posix()
    assert published_manifest["published_output_root"] == (workspace / "output").as_posix()
    assert "source_agent5_output_root" not in published_manifest
    assert not (workspace / "output" / "docs" / "etl_developer_agent").exists()
    assert calls["run_id"] == "run-001"
    assert calls["repo_path"] is None
    assert workspace not in Path(calls["output_root"]).parents
    filenames = [file.filename for file in calls["files"]]
    assert "agent5_orchestrator_handoff.json" in filenames
    assert any(name.startswith("build_spec_ref__") for name in filenames)
    assert (workspace / "output" / "context" / "agent5_orchestrator_handoff.json").is_file()


def test_agent5_quality_gate_failure_is_reviewable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "workspace" / "run-001"
    build_spec_ref = workspace / "output" / "docs" / "architecture_agent" / "build_spec.json"
    migration_plan_ref = workspace / "output" / "docs" / "architecture_agent" / "migration_plan.md"
    build_spec_ref.parent.mkdir(parents=True)
    build_spec_ref.write_text(
        json.dumps(
            {
                "pipeline_id": "claims_pipeline",
                "implementation_units": [
                    {
                        "unit_id": "claim_fact",
                        "source_job_name": "legacy_claim_job",
                        "outputs": ["curated.claim_fact"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    migration_plan_ref.write_text("# Migration Plan\n", encoding="utf-8")

    calls: dict[str, object] = {}

    class FakeRunner:
        def __init__(self, output_root: Path, status_callback=None) -> None:
            calls["output_root"] = output_root
            calls["status_callback"] = status_callback

        def run(self, files, run_id=None, repo_path=None):
            status_callback = calls["status_callback"]
            if status_callback:
                status_callback(
                    run_id,
                    status="RUNNING",
                    stage="VALIDATING_OUTPUT",
                    message="Running Agent 5 quality gate",
                    failed_checks=["ir_schema_not_generic_when_evidence_exists"],
                )
            source_output = Path(calls["output_root"]) / "run-001" / "output"
            generated_file = source_output / "pyspark" / "claim_job.py"
            generated_file.parent.mkdir(parents=True, exist_ok=True)
            generated_file.write_text("# generic pyspark\n", encoding="utf-8")
            report_ref = source_output / "docs" / "json" / "agent5_validation_report.json"
            report_ref.parent.mkdir(parents=True, exist_ok=True)
            report_ref.write_text(
                json.dumps(
                    {
                        "quality_gate": "FAIL",
                        "recommended_action": "NEEDS_AGENT5_RERUN",
                        "validation_results": [
                            {
                                "check_name": "ir_schema_not_generic_when_evidence_exists",
                                "status": "FAIL",
                                "severity": "BLOCKING",
                                "message": "Generated PySpark uses only generic record_id/value-style schemas.",
                                "path": generated_file.as_posix(),
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            summary_ref = source_output / "docs" / "readme" / "agent5_summary.md"
            summary_ref.parent.mkdir(parents=True, exist_ok=True)
            summary_ref.write_text("# Agent 5 Summary\n", encoding="utf-8")
            manifest_ref = source_output / "manifest" / "agent5_manifest.json"
            manifest_ref.parent.mkdir(parents=True, exist_ok=True)
            manifest_ref.write_text(
                json.dumps(
                    {
                        "status": "FAILED",
                        "quality_gate": "FAIL",
                        "recommended_action": "NEEDS_AGENT5_RERUN",
                        "artifacts": [
                            {
                                "artifact_type": "pyspark_job",
                                "path": generated_file.as_posix(),
                                "status": "generated",
                            }
                        ],
                        "validation_results": [
                            {
                                "check_name": "ir_schema_not_generic_when_evidence_exists",
                                "status": "FAIL",
                                "severity": "BLOCKING",
                                "message": "Generated PySpark uses only generic record_id/value-style schemas.",
                                "path": generated_file.as_posix(),
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            return SimpleNamespace(
                status="FAILED",
                quality_gate="FAIL",
                output_root=source_output.as_posix(),
                manifest_ref=manifest_ref.as_posix(),
                validation_report_ref=report_ref.as_posix(),
                summary_ref=summary_ref.as_posix(),
                recommended_action="NEEDS_AGENT5_RERUN",
            )

    monkeypatch.setattr(orchestrator_adapter, "Agent5Runner", FakeRunner)

    state = MMISGlobalState(
        run_id="run-001",
        workspace_path=workspace.as_posix(),
        target_config={"pipeline_name": "claims_pipeline"},
        build_spec_ref=build_spec_ref.as_posix(),
        migration_plan_ref=migration_plan_ref.as_posix(),
    )

    updated = orchestrator_adapter.run(state)

    assert updated.final_artifacts_ref == (workspace / "output" / "manifest" / "agent5_manifest.json").as_posix()
    assert Path(calls["output_root"]).as_posix() not in updated.final_artifacts_ref
    assert (workspace / "output" / "pyspark" / "claim_job.py").is_file()
    assert (workspace / "output" / "docs" / "json" / "agent5_validation_report.json").is_file()
    assert (workspace / "output" / "logs" / "agent_5.log").is_file()

    refresh_open_questions_for_node(updated, "agent_5")
    questions = [
        question
        for question in updated.open_questions
        if question.review_phase == MacroReviewPhase.IMPLEMENTATION
    ]
    assert questions == []


def test_agent5_snapshot_publishes_generated_files_before_final_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = tmp_path / "workspace" / "run-001"
    build_spec_ref = workspace / "output" / "docs" / "architecture_agent" / "build_spec.json"
    migration_plan_ref = workspace / "output" / "docs" / "architecture_agent" / "migration_plan.md"
    build_spec_ref.parent.mkdir(parents=True)
    build_spec_ref.write_text(
        json.dumps(
            {
                "pipeline_id": "claims_pipeline",
                "implementation_units": [
                    {
                        "unit_id": "claim_fact",
                        "source_job_name": "legacy_claim_job",
                        "outputs": ["curated.claim_fact"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    migration_plan_ref.write_text("# Migration Plan\n", encoding="utf-8")

    calls: dict[str, object] = {}

    class FakeRunner:
        def __init__(self, output_root: Path, status_callback=None) -> None:
            calls["output_root"] = output_root
            calls["status_callback"] = status_callback

        def run(self, files, run_id=None, repo_path=None):
            source_output = Path(calls["output_root"]) / "run-001" / "output"
            generated_files = {
                "dags/claim_dag.py": "# dag\n",
                "pyspark/claim_job.py": "# pyspark\n",
                "terraform/main.tf": "# terraform\n",
                "terraform/variables.tf": "# variables\n",
                "tests/test_claim_transformations.py": "# tests\n",
                "docs/readme/agent5_developer_notes.md": "# notes\n",
            }
            for relative_path, content in generated_files.items():
                destination = source_output / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text(content, encoding="utf-8")

            status_callback = calls["status_callback"]
            if status_callback:
                status_callback(
                    run_id,
                    status="RUNNING",
                    stage="VALIDATING_OUTPUT",
                    message="Running structural and semantic quality gate validation",
                    output_root=source_output.as_posix(),
                    artifact_count=5,
                )
            raise RuntimeError("validation worker stopped")

    monkeypatch.setattr(orchestrator_adapter, "Agent5Runner", FakeRunner)

    state = MMISGlobalState(
        run_id="run-001",
        workspace_path=workspace.as_posix(),
        target_config={"pipeline_name": "claims_pipeline"},
        build_spec_ref=build_spec_ref.as_posix(),
        migration_plan_ref=migration_plan_ref.as_posix(),
    )

    with pytest.raises(RuntimeError, match="validation worker stopped"):
        orchestrator_adapter.run(state)

    manifest_ref = workspace / "output" / "manifest" / "agent5_manifest.json"
    assert state.final_artifacts_ref == manifest_ref.as_posix()
    assert (workspace / "output" / "pyspark" / "claim_job.py").is_file()
    assert (workspace / "output" / "dags" / "claim_dag.py").is_file()
    assert (workspace / "output" / "terraform" / "main.tf").is_file()
    assert (workspace / "output" / "tests" / "test_claim_transformations.py").is_file()
    manifest = json.loads(manifest_ref.read_text(encoding="utf-8"))
    assert manifest["snapshot"] is True
    assert manifest["stage"] == "VALIDATING_OUTPUT"
    assert any(artifact["artifact_type"] == "pyspark_job" for artifact in manifest["artifacts"])
    persisted = load_state(workspace)
    assert persisted.final_artifacts_ref == manifest_ref.as_posix()


def test_agent5_adapter_requires_agent4_build_outputs(tmp_path: Path) -> None:
    state = MMISGlobalState(
        run_id="run-001",
        workspace_path=(tmp_path / "workspace" / "run-001").as_posix(),
    )

    with pytest.raises(ValueError, match="build_spec_ref"):
        orchestrator_adapter.run(state)


def test_agent5_validation_questions_are_grouped(tmp_path: Path) -> None:
    manifest_ref = tmp_path / "agent5_manifest.json"
    manifest_ref.write_text(
        json.dumps(
            {
                "validation_results": [
                    {
                        "check_name": "output_dir_exists",
                        "status": "PASS",
                        "severity": "WARNING",
                        "message": "Output directory present: dags",
                        "path": "output/dags",
                    },
                    {
                        "check_name": "dag_import",
                        "status": "FAIL",
                        "severity": "BLOCKING",
                        "message": "DAG import failed for claim pipeline.",
                        "path": "output/dags/claim_dag.py",
                    },
                    {
                        "check_name": "dag_import",
                        "status": "FAIL",
                        "severity": "BLOCKING",
                        "message": "DAG import failed for policy pipeline.",
                        "path": "output/dags/policy_dag.py",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    state = MMISGlobalState(
        run_id="run-001",
        final_artifacts_ref=manifest_ref.as_posix(),
        current_review_phase=MacroReviewPhase.IMPLEMENTATION,
    )

    refresh_open_questions_for_node(state, "agent_5")

    questions = [
        question
        for question in state.open_questions
        if question.review_phase == MacroReviewPhase.IMPLEMENTATION
    ]
    assert questions == []
