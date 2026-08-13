from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.Agents.etl_developer_agent import orchestrator_adapter
from tests.fixtures.global_state_factory import build_global_state
from tests.fixtures.sample_artifacts import write_agent5_required_inputs
from tests.helpers.filesystem import write_text


def test_agent5_adapter_requires_build_spec_ref(workspace_path: Path) -> None:
    state = build_global_state(
        workspace_path=workspace_path,
        migration_plan_ref=(workspace_path / "migration_plan.md").as_posix(),
    )

    with pytest.raises(ValueError, match="build_spec_ref"):
        orchestrator_adapter.run(state)


def test_agent5_adapter_requires_migration_plan_ref(workspace_path: Path) -> None:
    state = build_global_state(
        workspace_path=workspace_path,
        build_spec_ref=(workspace_path / "build_spec.json").as_posix(),
    )

    with pytest.raises(ValueError, match="migration_plan_ref"):
        orchestrator_adapter.run(state)


def test_agent5_adapter_includes_optional_refs_when_present(
    workspace_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refs = write_agent5_required_inputs(workspace_path)
    optional_ref = write_text(
        workspace_path / "output" / "docs" / "business_analysis_agent" / "future_state_brief.md",
        "# Future State\n",
    )
    calls: dict[str, object] = {}

    class FakeRunner:
        def __init__(self, output_root: Path, status_callback=None) -> None:
            calls["output_root"] = output_root

        def run(self, files, run_id=None, repo_path=None):
            calls["files"] = files
            source_output = Path(calls["output_root"]) / run_id / "output"
            manifest_ref = source_output / "manifest" / "agent5_manifest.json"
            manifest_ref.parent.mkdir(parents=True, exist_ok=True)
            manifest_ref.write_text(
                json.dumps({"status": "PUBLISHED", "quality_gate": "PASS"}),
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
    state = build_global_state(
        workspace_path=workspace_path,
        target_config={"pipeline_name": "claims_pipeline"},
        future_state_brief_ref=optional_ref.as_posix(),
        **refs,
    )

    updated = orchestrator_adapter.run(state)

    filenames = [file.filename for file in calls["files"]]
    assert "agent5_orchestrator_handoff.json" in filenames
    assert any(name.startswith("build_spec_ref__") for name in filenames)
    assert any(name.startswith("migration_plan_ref__") for name in filenames)
    assert any(name.startswith("future_state_brief_ref__") for name in filenames)
    assert updated.final_artifacts_ref == (
        workspace_path / "output" / "manifest" / "agent5_manifest.json"
    ).as_posix()


def test_agent5_adapter_uses_workspace_fallback_when_workspace_path_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    workspace = tmp_path / "workspace" / "fallback-run"
    refs = write_agent5_required_inputs(workspace)
    calls: dict[str, object] = {}

    class FakeRunner:
        def __init__(self, output_root: Path, status_callback=None) -> None:
            calls["output_root"] = output_root

        def run(self, files, run_id=None, repo_path=None):
            source_output = Path(calls["output_root"]) / run_id / "output"
            manifest_ref = source_output / "manifest" / "agent5_manifest.json"
            manifest_ref.parent.mkdir(parents=True, exist_ok=True)
            manifest_ref.write_text("{}", encoding="utf-8")
            return SimpleNamespace(
                status="PUBLISHED",
                quality_gate="PASS",
                output_root=source_output.as_posix(),
                manifest_ref=manifest_ref.as_posix(),
                recommended_action="ACCEPTABLE_FOR_REVIEW",
            )

    monkeypatch.setattr(orchestrator_adapter, "Agent5Runner", FakeRunner)
    state = build_global_state(
        run_id="fallback-run",
        workspace_path=None,
        build_spec_ref=Path(refs["build_spec_ref"]).relative_to(tmp_path).as_posix(),
        migration_plan_ref=Path(refs["migration_plan_ref"]).relative_to(tmp_path).as_posix(),
    )

    updated = orchestrator_adapter.run(state)

    assert updated.final_artifacts_ref == "workspace/fallback-run/output/manifest/agent5_manifest.json"
    assert (workspace / "output" / "context" / "agent5_orchestrator_handoff.json").is_file()

def test_agent5_handoff_file_includes_required_refs(workspace_path: Path) -> None:
    refs = write_agent5_required_inputs(workspace_path)
    state = build_global_state(
        workspace_path=workspace_path,
        target_config={"pipeline_name": "claims_pipeline"},
        **refs,
    )

    handoff_file = orchestrator_adapter._build_handoff_file(state, workspace_path)
    handoff = json.loads(handoff_file.content.decode("utf-8"))

    assert handoff_file.filename == "agent5_orchestrator_handoff.json"
    assert handoff["run_id"] == "run-001"
    assert handoff["pipeline_id"] == "claims_pipeline"
    assert handoff["upstream_refs"] == refs
    assert handoff["pipeline_technical_mapping"][0]["pipeline_id"] == "claims_pipeline"
    assert handoff["pipeline_technical_mapping"][0]["target_jobs"][0]["job_id"] == "claim_fact"


def test_agent5_handoff_file_includes_optional_upstream_refs(workspace_path: Path) -> None:
    refs = write_agent5_required_inputs(workspace_path)
    future_state_ref = write_text(
        workspace_path / "output" / "docs" / "business_analysis_agent" / "future_state_brief.md",
        "# Future State\n",
    )
    technical_spec_ref = write_text(
        workspace_path / "output" / "docs" / "document_code_agent" / "technical_spec.md",
        "# Technical Spec\n",
    )
    state = build_global_state(
        workspace_path=workspace_path,
        future_state_brief_ref=future_state_ref.as_posix(),
        technical_spec_ref=technical_spec_ref.as_posix(),
        **refs,
    )

    handoff = json.loads(
        orchestrator_adapter._build_handoff_file(state, workspace_path).content.decode("utf-8")
    )

    assert handoff["upstream_refs"]["build_spec_ref"] == refs["build_spec_ref"]
    assert handoff["upstream_refs"]["migration_plan_ref"] == refs["migration_plan_ref"]
    assert handoff["upstream_refs"]["future_state_brief_ref"] == future_state_ref.as_posix()
    assert handoff["upstream_refs"]["technical_spec_ref"] == technical_spec_ref.as_posix()


def test_agent5_handoff_file_is_serialized_to_workspace_context(workspace_path: Path) -> None:
    refs = write_agent5_required_inputs(workspace_path)
    state = build_global_state(
        workspace_path=workspace_path,
        target_config={"pipeline_name": "claims_pipeline", "schedule": "0 3 * * *"},
        **refs,
    )

    handoff_file = orchestrator_adapter._build_handoff_file(state, workspace_path)
    handoff_path = workspace_path / "output" / "context" / "agent5_orchestrator_handoff.json"
    handoff_from_file = json.loads(handoff_path.read_text(encoding="utf-8"))
    handoff_from_upload = json.loads(handoff_file.content.decode("utf-8"))

    assert handoff_path.is_file()
    assert handoff_from_file == handoff_from_upload
    assert handoff_from_file["document_type"] == "generic_portfolio_build_context"
    assert handoff_from_file["normalization_strategy"] == "generic_portfolio_job_inventory"
    assert handoff_from_file["target_config"] == {"pipeline_name": "claims_pipeline", "schedule": "0 3 * * *"}
    assert handoff_from_file["job_level_migration_actions"]["claim_fact"] == [
        "Build claim fact pipeline.",
        "Claim fact output is reconciled.",
    ]

def test_agent5_publish_delivery_outputs_copies_delivery_dirs_and_docs(workspace_path: Path, tmp_path: Path) -> None:
    source_output = tmp_path / "staging" / "output"
    files = {
        "dags/claims_dag.py": "# dag\n",
        "pyspark/claims_job.py": "# pyspark\n",
        "terraform/main.tf": "# terraform\n",
        "tests/test_claims_job.py": "# tests\n",
        "docs/json/agent5_validation_report.json": "{}\n",
        "docs/readme/agent5_summary.md": "# Summary\n",
        "agent5_context/source_inventory.json": "{}\n",
    }
    for relative_path, content in files.items():
        write_text(source_output / relative_path, content)
    manifest_ref = source_output / "manifest" / "agent5_manifest.json"
    manifest_ref.parent.mkdir(parents=True, exist_ok=True)
    manifest_ref.write_text(json.dumps({"status": "PUBLISHED"}), encoding="utf-8")
    result = SimpleNamespace(output_root=source_output.as_posix(), manifest_ref=manifest_ref.as_posix())

    published_manifest_ref = orchestrator_adapter._publish_delivery_outputs(result, workspace_path)

    assert published_manifest_ref == (workspace_path / "output" / "manifest" / "agent5_manifest.json").as_posix()
    assert (workspace_path / "output" / "dags" / "claims_dag.py").is_file()
    assert (workspace_path / "output" / "pyspark" / "claims_job.py").is_file()
    assert (workspace_path / "output" / "terraform" / "main.tf").is_file()
    assert (workspace_path / "output" / "tests" / "test_claims_job.py").is_file()
    assert (workspace_path / "output" / "docs" / "json" / "agent5_validation_report.json").is_file()
    assert (workspace_path / "output" / "docs" / "readme" / "agent5_summary.md").is_file()
    assert (workspace_path / "output" / "context" / "agent5_context" / "source_inventory.json").is_file()


def test_agent5_publish_delivery_outputs_rewrites_manifest_refs(workspace_path: Path, tmp_path: Path) -> None:
    source_output = tmp_path / "staging" / "run-001" / "output"
    pyspark_ref = write_text(source_output / "pyspark" / "claims_job.py", "# pyspark\n")
    manifest_ref = source_output / "manifest" / "agent5_manifest.json"
    manifest_ref.parent.mkdir(parents=True, exist_ok=True)
    manifest_ref.write_text(
        json.dumps(
            {
                "status": "PUBLISHED",
                "artifacts": [{"path": pyspark_ref.as_posix()}],
                "nested": {"refs": [pyspark_ref.as_posix()]},
            }
        ),
        encoding="utf-8",
    )
    result = SimpleNamespace(output_root=source_output.as_posix(), manifest_ref=manifest_ref.as_posix())

    published_manifest_ref = orchestrator_adapter._publish_delivery_outputs(result, workspace_path)
    published_manifest = json.loads(Path(published_manifest_ref).read_text(encoding="utf-8"))
    expected_ref = (workspace_path / "output" / "pyspark" / "claims_job.py").as_posix()

    assert published_manifest["artifacts"][0]["path"] == expected_ref
    assert published_manifest["nested"]["refs"] == [expected_ref]
    assert published_manifest["published_output_root"] == (workspace_path / "output").as_posix()


def test_agent5_publish_delivery_outputs_returns_original_manifest_when_output_missing(workspace_path: Path, tmp_path: Path) -> None:
    missing_output = tmp_path / "missing" / "output"
    original_manifest_ref = (tmp_path / "missing" / "manifest" / "agent5_manifest.json").as_posix()
    result = SimpleNamespace(output_root=missing_output.as_posix(), manifest_ref=original_manifest_ref)

    published_manifest_ref = orchestrator_adapter._publish_delivery_outputs(result, workspace_path)

    assert published_manifest_ref == original_manifest_ref
    assert not (workspace_path / "output").exists()

def test_agent5_quality_gate_pass_returns_published_final_artifacts_ref(
    workspace_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refs = write_agent5_required_inputs(workspace_path)

    class FakeRunner:
        def __init__(self, output_root: Path, status_callback=None) -> None:
            self.output_root = output_root

        def run(self, files, run_id=None, repo_path=None):
            source_output = self.output_root / run_id / "output"
            manifest_ref = source_output / "manifest" / "agent5_manifest.json"
            manifest_ref.parent.mkdir(parents=True, exist_ok=True)
            manifest_ref.write_text(
                json.dumps({"status": "PUBLISHED", "quality_gate": "PASS"}),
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
    state = build_global_state(workspace_path=workspace_path, **refs)

    updated = orchestrator_adapter.run(state)

    assert updated.final_artifacts_ref == (workspace_path / "output" / "manifest" / "agent5_manifest.json").as_posix()
    assert state.final_artifacts_ref is None
    assert Path(updated.final_artifacts_ref).is_file()


def test_agent5_quality_gate_failure_returns_updated_state_when_manifest_exists(
    workspace_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refs = write_agent5_required_inputs(workspace_path)

    class FakeRunner:
        def __init__(self, output_root: Path, status_callback=None) -> None:
            self.output_root = output_root

        def run(self, files, run_id=None, repo_path=None):
            source_output = self.output_root / run_id / "output"
            manifest_ref = source_output / "manifest" / "agent5_manifest.json"
            report_ref = source_output / "docs" / "json" / "agent5_validation_report.json"
            summary_ref = source_output / "docs" / "readme" / "agent5_summary.md"
            manifest_ref.parent.mkdir(parents=True, exist_ok=True)
            report_ref.parent.mkdir(parents=True, exist_ok=True)
            summary_ref.parent.mkdir(parents=True, exist_ok=True)
            manifest_ref.write_text(
                json.dumps({"status": "FAILED", "quality_gate": "FAIL"}),
                encoding="utf-8",
            )
            report_ref.write_text(json.dumps({"quality_gate": "FAIL"}), encoding="utf-8")
            summary_ref.write_text("# Failed Summary\n", encoding="utf-8")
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
    state = build_global_state(workspace_path=workspace_path, **refs)

    updated = orchestrator_adapter.run(state)

    assert updated.final_artifacts_ref == (workspace_path / "output" / "manifest" / "agent5_manifest.json").as_posix()
    assert Path(updated.final_artifacts_ref).is_file()
    assert (workspace_path / "output" / "docs" / "json" / "agent5_validation_report.json").is_file()
    assert (workspace_path / "output" / "docs" / "readme" / "agent5_summary.md").is_file()


def test_agent5_quality_gate_failure_raises_when_manifest_is_missing(
    workspace_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refs = write_agent5_required_inputs(workspace_path)

    class FakeRunner:
        def __init__(self, output_root: Path, status_callback=None) -> None:
            self.output_root = output_root

        def run(self, files, run_id=None, repo_path=None):
            source_output = self.output_root / run_id / "output"
            source_output.mkdir(parents=True, exist_ok=True)
            missing_manifest_ref = source_output / "manifest" / "agent5_manifest.json"
            return SimpleNamespace(
                status="FAILED",
                quality_gate="FAIL",
                output_root=source_output.as_posix(),
                manifest_ref=missing_manifest_ref.as_posix(),
                validation_report_ref=None,
                summary_ref=None,
                recommended_action="NEEDS_AGENT5_RERUN",
            )

    monkeypatch.setattr(orchestrator_adapter, "Agent5Runner", FakeRunner)
    state = build_global_state(workspace_path=workspace_path, **refs)

    with pytest.raises(RuntimeError, match="did not pass quality gate"):
        orchestrator_adapter.run(state)
