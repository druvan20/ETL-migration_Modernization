from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from app.Agents.etl_developer_agent import runner as runner_module
from app.Agents.etl_developer_agent.runner import Agent5Runner
from tests.fixtures.sample_agent5_contracts import sample_uploaded_file


def test_runner_run_delegates_to_agent5_graph(monkeypatch, tmp_path: Path) -> None:
    calls = {}
    expected = SimpleNamespace(run_id="run-001")

    def fake_run_agent5_graph(files, run_id=None, repo_path=None, output_root=None, status_callback=None):
        calls.update(
            files=files,
            run_id=run_id,
            repo_path=repo_path,
            output_root=output_root,
            status_callback=status_callback,
        )
        return expected

    callback = lambda *args, **kwargs: None
    monkeypatch.setattr(runner_module, "run_agent5_graph", fake_run_agent5_graph)
    files = [sample_uploaded_file()]

    result = Agent5Runner(output_root=tmp_path, status_callback=callback).run(files, run_id="run-001", repo_path="repo")

    assert result is expected
    assert calls == {
        "files": files,
        "run_id": "run-001",
        "repo_path": "repo",
        "output_root": tmp_path,
        "status_callback": callback,
    }


def test_runner_repair_delegates_to_repair_graph(monkeypatch, tmp_path: Path) -> None:
    calls = {}
    expected = SimpleNamespace(run_id="repair-001")

    def fake_run_agent5_repair_graph(source_run_id, repair_run_id=None, output_root=None, status_callback=None):
        calls.update(
            source_run_id=source_run_id,
            repair_run_id=repair_run_id,
            output_root=output_root,
            status_callback=status_callback,
        )
        return expected

    callback = lambda *args, **kwargs: None
    monkeypatch.setattr(runner_module, "run_agent5_repair_graph", fake_run_agent5_repair_graph)

    result = Agent5Runner(output_root=tmp_path, status_callback=callback).repair("source-001", "repair-001")

    assert result is expected
    assert calls == {
        "source_run_id": "source-001",
        "repair_run_id": "repair-001",
        "output_root": tmp_path,
        "status_callback": callback,
    }


def test_runner_legacy_run_structure_creates_expected_paths(tmp_path: Path) -> None:
    paths = Agent5Runner(output_root=tmp_path)._create_run_structure("legacy-run")

    assert paths.input_dir.is_dir()
    assert paths.output_dir.is_dir()
    assert paths.dags_dir.is_dir()
    assert paths.pyspark_dir.is_dir()
    assert paths.terraform_dir.is_dir()
    assert paths.tests_dir.is_dir()


def test_runner_status_callback_receives_expected_stage() -> None:
    events = []
    runner = Agent5Runner(status_callback=lambda run_id, **payload: events.append((run_id, payload)))

    runner._emit_status("run-001", status="RUNNING", stage="VALIDATING_INPUT", message="Loading", generation_attempts=1)

    assert events == [
        (
            "run-001",
            {
                "status": "RUNNING",
                "stage": "VALIDATING_INPUT",
                "message": "Loading",
                "generation_attempts": 1,
            },
        )
    ]