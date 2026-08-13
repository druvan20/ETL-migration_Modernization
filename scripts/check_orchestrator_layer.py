from __future__ import annotations

import argparse
import asyncio
import compileall
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

_CHECK_WORKSPACE_ROOT: Path | None = None


def _check_config():
    from app.Agents.orchestrator.config import OrchestratorConfig

    root = _CHECK_WORKSPACE_ROOT or Path(tempfile.gettempdir()) / "mmis_orchestrator_layer_check"
    return OrchestratorConfig(workspace_root=root)


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


CheckFn = Callable[[], None]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run MMIS global orchestrator layer checks.",
    )
    parser.add_argument(
        "--with-pytest",
        action="store_true",
        help="Also run pytest if it is installed in the active environment.",
    )
    args = parser.parse_args()

    setup_checks: list[tuple[str, CheckFn]] = [
        ("compile app and tests", check_compile),
        ("required Python dependencies", check_required_dependencies),
    ]
    behavior_checks: list[tuple[str, CheckFn]] = [
        ("import orchestrator modules", check_imports),
        ("graph metadata", check_graph_metadata),
        ("bootstrap and workspace persistence", check_bootstrap_persistence),
        ("HITL routing decisions", check_hitl_routing),
        ("artifact ownership enforcement", check_artifact_ownership),
        ("protected global state validation", check_protected_state_validation),
    ]

    print("MMIS orchestrator layer check")
    print(f"repo: {REPO_ROOT}")
    print(f"python: {sys.executable}")

    workspace_tmp = tempfile.TemporaryDirectory(prefix="mmis_orchestrator_layer_check_")
    global _CHECK_WORKSPACE_ROOT
    _CHECK_WORKSPACE_ROOT = Path(workspace_tmp.name)

    failures: list[str] = []
    try:
        return _run_checks(setup_checks, behavior_checks, args, failures)
    finally:
        _CHECK_WORKSPACE_ROOT = None
        workspace_tmp.cleanup()


def _run_checks(
    setup_checks: list[tuple[str, CheckFn]],
    behavior_checks: list[tuple[str, CheckFn]],
    args: argparse.Namespace,
    failures: list[str],
) -> int:
    for name, check in setup_checks:
        try:
            check()
        except Exception as exc:
            failures.append(name)
            print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
            print_setup_help()
            return 1
        else:
            print(f"[PASS] {name}")

    for name, check in behavior_checks:
        try:
            check()
        except Exception as exc:
            failures.append(name)
            print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
        else:
            print(f"[PASS] {name}")

    if args.with_pytest:
        try:
            run_pytest()
        except Exception as exc:
            failures.append("pytest")
            print(f"[FAIL] pytest: {type(exc).__name__}: {exc}")
        else:
            print("[PASS] pytest")

    if failures:
        print("\nFAILED checks:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print("\nAll orchestrator layer checks passed.")
    return 0


def check_compile() -> None:
    app_ok = compileall.compile_dir(
        REPO_ROOT / "app",
        quiet=1,
        force=False,
    )
    tests_ok = compileall.compile_dir(
        REPO_ROOT / "tests",
        quiet=1,
        force=False,
    )
    if not app_ok or not tests_ok:
        raise AssertionError("compileall reported at least one failure")


def check_required_dependencies() -> None:
    missing_packages = [
        package_name
        for package_name in ("pydantic",)
        if importlib.util.find_spec(package_name) is None
    ]
    if missing_packages:
        joined = ", ".join(missing_packages)
        raise RuntimeError(f"missing required package(s): {joined}")


def print_setup_help() -> None:
    print("\nDependency setup options:")
    print("1. Install dependencies into the active environment:")
    print("   python -m pip install -r requirements.txt")
    print("\n2. Or use the project virtualenv explicitly after installing:")
    print("   .\\venv\\Scripts\\python.exe -m pip install -r requirements.txt")
    print("   .\\venv\\Scripts\\python.exe scripts\\check_orchestrator_layer.py")
    print("\n3. Or run inside Docker, where dependencies are installed during build:")
    print("   docker compose run --rm mmis-api python scripts/check_orchestrator_layer.py")


def check_imports() -> None:
    import app.mmis_global_state  # noqa: F401
    import app.Agents.orchestrator.artifacts  # noqa: F401
    import app.Agents.orchestrator.bootstrap  # noqa: F401
    import app.Agents.orchestrator.gates  # noqa: F401
    import app.Agents.orchestrator.graph  # noqa: F401
    import app.Agents.orchestrator.hitl  # noqa: F401
    import app.Agents.orchestrator.nodes  # noqa: F401
    import app.Agents.orchestrator.persistence  # noqa: F401
    import app.Agents.orchestrator.routing  # noqa: F401
    import app.Agents.orchestrator.state_validation  # noqa: F401


def check_graph_metadata() -> None:
    from app.Agents.orchestrator.graph import (
        get_entry_node_name,
        get_graph_node_names,
        get_static_flow_edges,
    )

    expected_nodes = {
        "agent_1",
        "agent_2",
        "human_gateway",
        "agent_3",
        "macro_review_gateway",
        "agent_4",
        "agent_5",
        "completed",
        "failed",
    }
    expected_edges = [
        ("agent_1", "agent_2"),
        ("agent_2", "human_gateway"),
        ("human_gateway", "agent_3"),
        ("agent_3", "macro_review_gateway"),
        ("macro_review_gateway", "agent_4"),
        ("agent_4", "macro_review_gateway"),
        ("macro_review_gateway", "agent_5"),
        ("agent_5", "macro_review_gateway"),
        ("macro_review_gateway", "completed"),
    ]

    assert set(get_graph_node_names()) == expected_nodes
    assert get_static_flow_edges() == expected_edges
    assert get_entry_node_name() == "agent_1"
    assert get_entry_node_name("agent_4") == "agent_4"


def check_bootstrap_persistence() -> None:
    from app.Agents.orchestrator.bootstrap import create_initial_state
    from app.Agents.orchestrator.config import OrchestratorConfig
    from app.Agents.orchestrator.persistence import (
        WORKSPACE_DIRS,
        ensure_workspace,
        load_state,
        save_hitl_log,
        save_state,
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        state = create_initial_state(
            config=OrchestratorConfig(workspace_root=Path(tmp_dir)),
        )
        workspace = ensure_workspace(state)
        for relative_path in WORKSPACE_DIRS:
            assert (workspace / relative_path).is_dir()

        state_path = save_state(state)
        hitl_path = save_hitl_log(state)
        loaded = load_state(state_path)

        assert state_path.exists()
        assert hitl_path.exists()
        assert loaded.run_id == state.run_id
        assert loaded.workspace_path == state.workspace_path


def check_hitl_routing() -> None:
    from app.Agents.orchestrator.bootstrap import create_initial_state
    from app.Agents.orchestrator.config import GateID
    from app.Agents.orchestrator.gates import (
        GateDecision,
        apply_gate_decision,
        create_pending_gate,
    )
    from app.Agents.orchestrator.routing import route_after_gate
    from app.mmis_global_state import (
        DecisionType,
        FeedbackImpact,
        GateStatus,
        MacroReviewPhase,
        RunStatus,
    )

    rework = create_initial_state(config=_check_config())
    create_pending_gate(
        rework,
        GateID.MACRO_GATE_5,
        created_at="2026-07-01T00:00:00+00:00",
    )
    apply_gate_decision(
        rework,
        GateDecision(
            gate_id=GateID.MACRO_GATE_5,
            decision_type=DecisionType.REWORK,
            reviewer="automation",
            feedback_impact=FeedbackImpact.ARCHITECTURE,
            timestamp="2026-07-01T00:05:00+00:00",
        ),
    )
    assert route_after_gate(rework, GateID.MACRO_GATE_5) == "agent_4"
    assert (
        rework.gates[GateID.MACRO_GATE_5.value].status
        == GateStatus.REWORK_REQUESTED
    )
    assert rework.gates[GateID.MACRO_GATE_5.value].created_at == "2026-07-01T00:00:00+00:00"

    macro_approval = create_initial_state(config=_check_config())
    create_pending_gate(
        macro_approval,
        GateID.MACRO_REVIEW_GATEWAY,
        review_phase=MacroReviewPhase.ARCHITECTURE,
    )
    apply_gate_decision(
        macro_approval,
        GateDecision(
            gate_id=GateID.MACRO_REVIEW_GATEWAY,
            decision_type=DecisionType.APPROVE,
            reviewer="automation",
        ),
    )
    assert route_after_gate(macro_approval, GateID.MACRO_REVIEW_GATEWAY) == "agent_5"

    reject = create_initial_state(config=_check_config())
    create_pending_gate(reject, GateID.HUMAN_GATEWAY)
    apply_gate_decision(
        reject,
        GateDecision(
            gate_id=GateID.HUMAN_GATEWAY,
            decision_type=DecisionType.REJECT,
            reviewer="automation",
            feedback_impact=FeedbackImpact.DOCUMENTATION,
            notes="Reject this version and regenerate.",
        ),
    )
    assert reject.status != RunStatus.FAILED
    assert reject.gates[GateID.HUMAN_GATEWAY.value].status == GateStatus.REWORK_REQUESTED
    assert route_after_gate(reject, GateID.HUMAN_GATEWAY) == "agent_2"
    escalate = create_initial_state(config=_check_config())
    create_pending_gate(escalate, GateID.MACRO_GATE_3)
    apply_gate_decision(
        escalate,
        GateDecision(
            gate_id=GateID.MACRO_GATE_3,
            decision_type=DecisionType.ESCALATE,
            reviewer="automation",
            notes="Escalate smoke.",
        ),
    )
    assert escalate.status == RunStatus.BLOCKED
    assert route_after_gate(escalate, GateID.MACRO_GATE_3) == "__end__"


def check_artifact_ownership() -> None:
    from app.Agents.orchestrator.bootstrap import create_initial_state
    from app.Agents.orchestrator.nodes import _run_node
    from app.mmis_global_state import RunStatus

    owned = create_initial_state(config=_check_config())
    owned_result = asyncio.run(
        _run_node(
            owned,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="automation",
            entrypoint=lambda state: (
                setattr(state, "manifest_ref", "workspace/run/output/docs/manifest/manifest.json")
                or
                setattr(
                    state,
                    "analysis_report_ref",
                    "workspace/run/output/context/legacy_analysis_report.json",
                )
                or state
            ),
        ),
    )
    assert owned_result.analysis_report_ref == "workspace/run/output/context/legacy_analysis_report.json"
    assert not owned_result.errors

    async_owned = create_initial_state(config=_check_config())

    async def async_agent_1(state):
        state.manifest_ref = "workspace/run/output/docs/manifest/manifest.json"
        state.analysis_report_ref = "workspace/run/output/context/legacy_analysis_report.json"
        return state

    async_owned_result = asyncio.run(
        _run_node(
            async_owned,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="automation",
            entrypoint=async_agent_1,
        ),
    )
    assert async_owned_result.analysis_report_ref == "workspace/run/output/context/legacy_analysis_report.json"
    assert not async_owned_result.errors

    unauthorized = create_initial_state(config=_check_config())
    unauthorized_result = asyncio.run(
        _run_node(
            unauthorized,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="automation",
            entrypoint=lambda state: (
                setattr(state, "technical_spec_ref", "workspace/run/output/docs/spec.md")
                or state
            ),
        ),
    )
    assert unauthorized_result.status == RunStatus.BLOCKED
    assert unauthorized_result.technical_spec_ref is None
    assert unauthorized_result.errors[-1].error_type == "UNAUTHORIZED_ARTIFACT_REF_UPDATE"

    agent_2_owned = create_initial_state(config=_check_config())

    async def async_agent_2(state):
        state.technical_spec_ref = "workspace/run/output/docs/technical.md"
        state.functional_spec_ref = "workspace/run/output/docs/functional.md"
        state.metadata_sidecar_ref = "workspace/run/output/docs/metadata_sidecar.json"
        state.tech_function_spec_ref = "workspace/run/output/docs/technical.md"
        return state

    agent_2_result = asyncio.run(
        _run_node(
            agent_2_owned,
            node_name="agent_2",
            status=RunStatus.DOCUMENTING,
            agent_name="document_code_agent",
            phase="automation",
            entrypoint=async_agent_2,
        ),
    )
    assert agent_2_result.technical_spec_ref == "workspace/run/output/docs/technical.md"
    assert agent_2_result.functional_spec_ref == "workspace/run/output/docs/functional.md"
    assert agent_2_result.metadata_sidecar_ref == "workspace/run/output/docs/metadata_sidecar.json"
    assert agent_2_result.tech_function_spec_ref == "workspace/run/output/docs/technical.md"
    assert not agent_2_result.errors


def check_protected_state_validation() -> None:
    from app.Agents.orchestrator.bootstrap import create_initial_state
    from app.Agents.orchestrator.nodes import _run_node
    from app.mmis_global_state import RunStatus

    state = create_initial_state(config=_check_config())
    original_run_id = state.run_id
    result = asyncio.run(
        _run_node(
            state,
            node_name="agent_1",
            status=RunStatus.ANALYSING,
            agent_name="analyse_code_agent",
            phase="automation",
            entrypoint=lambda current: setattr(current, "run_id", "corrupted") or current,
        ),
    )

    assert result.status == RunStatus.BLOCKED
    assert result.run_id == original_run_id
    assert result.errors[-1].error_type == "UNAUTHORIZED_GLOBAL_STATE_UPDATE"


def run_pytest() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q"],
        cwd=REPO_ROOT,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"pytest exited with status {completed.returncode}")


if __name__ == "__main__":
    raise SystemExit(main())
